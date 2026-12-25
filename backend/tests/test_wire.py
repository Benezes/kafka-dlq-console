import struct

import pytest

from apps.common.exceptions import DomainError
from apps.common.wire import decode_headers, decode_integer, describe_headers, encode_headers, payload_format
from apps.triage.grouping import identify_exception
from tests.helpers import spring_headers


@pytest.mark.parametrize("prefix,source", [("kafka_dlt-", "spring-kafka"), ("kafka_", "spring-retryable-topic")])
def test_spring_binary_headers_are_decoded(prefix, source):
    identity = identify_exception(tuple(spring_headers(partition=3, offset=5_000_000_000, prefix=prefix, group="billing")))
    assert identity.source == source
    assert identity.exception_type == "java.lang.IllegalStateException"
    assert identity.message == "boom"
    assert identity.original_topic == "orders"
    assert identity.original_partition == 3
    assert identity.original_offset == 5_000_000_000
    assert identity.original_timestamp == 1_700_000_000_123
    assert identity.consumer_group == "billing"


def test_retryable_topic_reads_the_group_from_the_dlt_prefixed_header():
    headers = (*spring_headers(prefix="kafka_"), ("kafka_dlt-original-consumer-group", b"spring-retry"))
    identity = identify_exception(headers)
    assert (identity.source, identity.consumer_group) == ("spring-retryable-topic", "spring-retry")


def test_appended_original_headers_keep_the_first_origin():
    headers = (*spring_headers(offset=7), *spring_headers(topic="orders-retry-0", offset=99))
    identity = identify_exception(headers)
    assert (identity.original_topic, identity.original_offset) == ("orders", 7)


def test_integer_decoding_only_uses_binary_when_width_is_known():
    assert decode_integer(b"42") == 42
    assert decode_integer(struct.pack(">i", 42), 4) == 42
    assert decode_integer(struct.pack(">i", -1), 4) == -1
    assert decode_integer(b"abcd") is None
    assert decode_integer(b"\x00\x01", 4) is None


@pytest.mark.parametrize(
    "value,kind,schema_id",
    [
        (b"\x00\x00\x00\x00\x2a\x02\x04", "confluent", 42),
        (b"\x00\xff\xff\xff\xff", "confluent", 4_294_967_295),
        (b"\x00\x00\x00", "binary", None),
        (b"\xff\xfe", "binary", None),
        ("{\"name\":\"São Paulo\"}".encode(), "text", None),
        (None, "text", None),
    ],
)
def test_payload_format(value, kind, schema_id):
    detected = payload_format(value)
    assert (detected.kind, detected.schema_id) == (kind, schema_id)


def test_headers_round_trip_with_duplicates_nulls_and_binary():
    headers = (("a", b"1"), ("a", b"2"), ("empty", b""), ("null", None), ("bin", b"\x00\xff"))
    assert decode_headers(encode_headers(headers)) == headers


def test_known_binary_headers_show_hex_and_decoded_value():
    described = describe_headers((("kafka_dlt-original-partition", struct.pack(">i", 2)),))
    assert described == [
        {"name": "kafka_dlt-original-partition", "value": "00000002", "encoding": "hex", "decoded": 2}
    ]


@pytest.mark.parametrize(
    "items",
    [{"a": "b"}, [{"name": "", "value": "x", "encoding": "text"}], [{"name": "a", "value": "zz", "encoding": "hex"}], [{"name": "a", "value": "x"}], [{"name": "a", "value": "\ud800", "encoding": "text"}]],
)
def test_invalid_headers_are_rejected(items):
    with pytest.raises(DomainError):
        decode_headers(items)
