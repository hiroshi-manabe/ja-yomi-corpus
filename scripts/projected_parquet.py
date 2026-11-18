"""Opt-in sparse reader for nearby projected columns in pinned FineWeb2 row groups."""

from source_snapshot import DEFAULT_COLUMNS, ShardReader, VirtualParquet


MAX_WINDOW = 8 << 20
MAX_EXTRA = 96 << 10


def projected_window(group, columns, data_end):
    """Choose a short byte envelope when its gaps cost at most 6.25% extra."""
    names = set(columns)
    if len(names) < 2:
        return None
    offsets = []
    for index in range(group.num_columns):
        chunk = group.column(index)
        if chunk.path_in_schema not in names:
            continue
        if chunk.file_path:
            return None
        data = chunk.data_page_offset
        dictionary = chunk.dictionary_page_offset
        if data is None or data < 4 or (dictionary is not None and not 4 <= dictionary <= data):
            return None
        begin = dictionary if dictionary is not None else data
        end = begin + chunk.total_compressed_size
        if not begin < end <= data_end:
            return None
        offsets.append((begin,end))
    if len(offsets) != len(names):
        return None
    offsets.sort()
    if any(left[1] > right[0] for left, right in zip(offsets,offsets[1:])):
        return None
    begin, end = offsets[0][0], offsets[-1][1]
    volume = sum(stop-start for start,stop in offsets)
    extra = end-begin-volume
    if end-begin > MAX_WINDOW or extra > MAX_EXTRA or extra*16 > volume:
        return None
    return begin, end


class ProjectionSource(VirtualParquet):
    def __init__(self, shard):
        super().__init__(shard, read_ahead=0)
        self.window = None

    def read(self, size=-1):
        if size >= 0 and self.window is not None:
            begin, payload = self.window
            start = self.position-begin
            if 0 <= start <= start+size <= len(payload):
                self.position += size
                return payload[start:start+size]
        return super().read(size)

    def close(self):
        self.window = None
        super().close()


class ProjectedShardReader(ShardReader):
    """Use the normal validated footer and Arrow decoder; prefetch only a close projection."""

    def __init__(self, shard):
        self.shard = shard
        self.source = ProjectionSource(shard)
        self.parquet = None

    def rows(self, group_number, columns=DEFAULT_COLUMNS, *, text_mask=None):
        columns = tuple(columns)
        if not 0 <= group_number < len(self.groups):
            raise IndexError('Row group outside shard')
        metadata = self.parquet.metadata.row_group(group_number)
        data_end = self.shard.size-self.shard.footer_length-8
        window = projected_window(metadata, columns, data_end)
        if window:
            begin, end = window
            # Only complete, Content-Range-validated responses reach this cache.
            self.source.window = (begin, self.source.fetch(begin,end))
        try:
            yield from super().rows(group_number, columns, text_mask=text_mask)
        finally:
            self.source.window = None
