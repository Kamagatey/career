from utils.deduplication import canonicalize_url, dedup_key, find_duplicate

def test_tracking_params_ignored():
    a = canonicalize_url("https://Jobs.org/job/1/?utm_source=x&id=5")
    b = canonicalize_url("https://jobs.org/job/1?id=5&fbclid=z")
    assert a == b

def test_find_duplicate_by_url_and_key():
    k = dedup_key("wb", "Data Scientist", "Washington")
    ex = [{"official_url": "https://jobs.org/job/1", "dedup_key": k}]
    assert find_duplicate("https://jobs.org/job/1?utm_x=1", "other", ex)
    assert find_duplicate("https://jobs.org/job/2", k, ex)
    assert not find_duplicate("https://jobs.org/job/2", "zzz", ex)
