import hashlib
from contextlib import nullcontext
from dataclasses import replace
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from projected_parquet import ProjectedShardReader, ProjectionSource, projected_window
from source_snapshot import REVISION, Shard, ShardReader, VirtualParquet


class Windows(unittest.TestCase):
    def window(self, spans, columns=('text','url'), data_end=1<<28):
        chunks = [SimpleNamespace(path_in_schema=name, data_page_offset=data, dictionary_page_offset=dictionary,
                                  total_compressed_size=n, file_path='') for name,data,dictionary,n in spans]
        group = SimpleNamespace(num_columns=len(chunks), column=chunks.__getitem__)
        return projected_window(group, columns, data_end)

    def test_close_projection_skips_intervening_data(self):
        chunks=[('text',28,4,1024),('dump',1028,None,42),('url',1090,1070,100)]
        self.assertEqual(self.window(chunks), (4,1170))
        self.assertEqual(self.window(chunks,('url','text')), (4,1170))
        for wanted in [('text',),('text','missing')]:
            self.assertIsNone(self.window(chunks,wanted))

    def test_excess_bytes_and_malformed_metadata_fall_back(self):
        self.assertIsNone(self.window([('text',4,None,1000),('url',4000,None,100)]))
        self.assertIsNone(self.window([('text',4,None,9<<20),('url',(9<<20)+4,None,100)]))
        self.assertIsNone(self.window([('text',12,20,1000),('url',1024,None,100)]))
        self.assertIsNone(self.window([('text',4,None,1000),('url',504,None,100)]))
        self.assertIsNone(self.window([('text',4,None,1000),('url',1004,None,100)],data_end=1000))


class Stream(unittest.TestCase):
    def setUp(self):
        try:
            import pyarrow as pa
            import pyarrow.parquet as pq
            import requests  # The sparse transport normally owns an HTTP session.
        except ImportError:
            self.skipTest('PyArrow and requests are required')
        table = pa.table({'id':range(420),'text':['Japanese %04d'%j for j in range(420)],
                          'url':['https://example.test/%d'%j for j in range(420)]})
        out=pa.BufferOutputStream()
        pq.write_table(table,out,row_group_size=210)
        self.data=out.getvalue().to_pybytes()
        footer=struct.unpack('<I',self.data[-8:-4])[0]
        self.shard=Shard(0,200,'unused',len(self.data),420,2,footer,hashlib.sha256(self.data).hexdigest())

    def test_equal_rows_cleanup_and_failure(self):
        calls=[]
        data=self.data
        def fetch(proxy,start,stop):
            calls.append((start,stop))
            return data[start:stop]
        with patch.object(VirtualParquet,'fetch',fetch):
            with ShardReader(self.shard,0) as old, ProjectedShardReader(self.shard) as new:
                for g in range(2):
                    self.assertEqual(list(old.rows(g,('text','url'))),list(new.rows(g,('text','url'))))
                partial=new.rows(0,('text','url'));next(partial);partial.close()
                self.assertIsNone(new.source.window)
                calls.clear()
                self.assertEqual(len(list(new.rows(0,('text','url')))),210)
                self.assertEqual(len(calls),1)
                with patch.object(new.source,'fetch',side_effect=OSError('incomplete response')):
                    with self.assertRaises(OSError):
                        list(new.rows(0,('text','url')))
                self.assertIsNone(new.source.window)
                self.assertEqual(len(list(new.rows(0,('text','url')))),210)

    def test_footer_geometry_is_checked_before_reading_rows(self):
        calls = []
        def fetch(proxy, begin, end):
            calls.append((begin,end))
            return self.data[begin:end]
        with patch.object(VirtualParquet,'fetch',fetch):
            with self.assertRaisesRegex(ValueError,'metadata disagrees'):
                with ProjectedShardReader(replace(self.shard,rows=421)):
                    self.fail('Invalid geometry opened')
            self.assertEqual(calls,[(self.shard.size-self.shard.footer_length-8,self.shard.size)])
        with patch.object(VirtualParquet,'fetch',return_value=self.data[:-4]+b'FAIL'):
            with self.assertRaisesRegex(ValueError,'footer'):
                with ProjectedShardReader(self.shard):
                    self.fail('Invalid trailer opened')

    def test_immutable_url_and_strict_remote_range(self):
        shard = self.shard
        good = {'Content-Range':f'bytes 4-7/{shard.size}'}
        cases = [(200,good,b'xxxx'), (206,{'Content-Range':f'bytes 5-8/{shard.size}'},b'xxxx'),
                 (206,good,b'xx')]
        for status,headers,body in cases:
            with self.subTest(status=status,headers=headers,body=body), ProjectionSource(shard) as transport:
                response = Mock(status_code=status,headers=headers,content=body)
                transport.session.get = Mock(return_value=nullcontext(response))
                with patch('source_snapshot.time.sleep'):
                    with self.assertRaises(OSError):
                        transport.fetch(4,8)
                self.assertEqual(transport.bytes_received,0)
                self.assertEqual(transport.session.get.call_count,5)
                args,kwargs=transport.session.get.call_args
                self.assertIn('/resolve/'+REVISION+'/',args[0])
                self.assertEqual(kwargs['headers']['Range'],'bytes=4-7')
                self.assertIsNone(transport.window)
