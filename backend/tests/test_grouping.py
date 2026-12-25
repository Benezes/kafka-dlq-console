from apps.triage.grouping import identify_exception as identify_raw
from tests.fakes import raw_headers


def identify_exception(headers):
    return identify_raw(raw_headers(headers))


def test_spring_kafka_headers_are_grouped():
    identity = identify_exception(
        {
            "kafka_dlt-exception-fqcn": "java.lang.IllegalArgumentException",
            "kafka_dlt-exception-cause-fqcn": "java.lang.NumberFormatException",
            "kafka_dlt-exception-message": "bad id",
            "kafka_dlt-original-topic": "orders",
            "kafka_dlt-original-partition": "1",
            "kafka_dlt-original-offset": "44",
        }
    )
    assert identity.source == "spring-kafka"
    assert identity.exception_type == "java.lang.IllegalArgumentException"
    assert identity.cause == "java.lang.NumberFormatException"
    assert identity.original_topic == "orders"
    assert identity.original_partition == 1
    assert identity.original_offset == 44


def test_kafka_connect_headers_are_grouped():
    identity = identify_exception(
        {
            "__connect.errors.exception.class.name": "org.apache.kafka.connect.errors.DataException",
            "__connect.errors.exception.message": "Conversion failed",
            "__connect.errors.topic": "payments",
            "__connect.errors.partition": "2",
            "__connect.errors.offset": "9",
        }
    )
    assert identity.source == "kafka-connect"
    assert identity.original_topic == "payments"
    assert identity.original_offset == 9


def test_generic_and_fallback_grouping():
    generic = identify_exception({"x-exception": "TimeoutError", "x-error-message": "slow"})
    assert generic.source == "generic"
    fallback = identify_exception({"foo": "bar"})
    assert fallback.source == "fallback"
    assert fallback.exception_type == "UnknownError"
