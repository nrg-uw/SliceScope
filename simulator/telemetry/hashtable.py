# bucket -> dictionary
# row -> (hash_function, list of buckets)
# hash_table -> list of rows

import mmh3


def create_hash_function_mm3(seed: int, w: int):
    def hash_function(value) -> int:
        value_str = str(value)
        hashed_value = mmh3.hash(value_str, seed)
        return hashed_value % w

    return hash_function


class HashTable:
    def __init__(self, w=1000, d=2):
        self.hash_table = []
        for row_index in range(d):
            hash_function = create_hash_function_mm3(seed=row_index, w=w)
            buckets = [{} for _ in range(w)]
            row = (hash_function, buckets)
            self.hash_table.append(row)

    def lookup_bucket(self, key):
        for row in self.hash_table:
            hash_function, buckets = row
            bucket_index = hash_function(key)
            bucket = buckets[bucket_index]
            if bucket.get("key") == key:
                return bucket
        return None

    def create_bucket(self, row_index, bucket_index, key, data):
        bucket = {}
        bucket["key"] = key
        bucket["row"] = row_index
        bucket["col"] = bucket_index
        bucket.update(data)
        return bucket

    def update_buckets(self, key, data):
        for idx, row in enumerate(self.hash_table):
            hash_function, buckets = row
            bucket_index = hash_function(key)
            bucket = buckets[bucket_index]
            if bucket.get("key") == key:
                bucket.update(data)
            else:
                new_bucket = self.create_bucket(idx, bucket_index, key, data)
                buckets[bucket_index] = new_bucket

    def print_table(self):
        for idx, row in enumerate(self.hash_table):
            hash_function, buckets = row
            print(f"Row {idx}: {buckets}")
