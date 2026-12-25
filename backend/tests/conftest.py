import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.clusters.kafka_client import set_gateway
from apps.clusters.models import Cluster, DlqTopic
from apps.common.wire import encode_headers
from tests.fakes import FakeKafkaGateway, raw_headers


@pytest.fixture(autouse=True)
def reset_throttles():
    cache.clear()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(db):
    return get_user_model().objects.create_user(username="operator", password="OperatorPass1!")


@pytest.fixture
def auth_client(api_client, user):
    api_client.force_login(user)
    return api_client


@pytest.fixture
def kafka():
    gateway = FakeKafkaGateway()
    set_gateway(gateway)
    yield gateway
    set_gateway(None)


@pytest.fixture
def cluster(db):
    return Cluster.objects.create(
        name="local",
        bootstrap_servers="localhost:9092",
        security_protocol=Cluster.SecurityProtocol.PLAINTEXT,
    )


@pytest.fixture
def dlq_topic(cluster):
    return DlqTopic.objects.create(cluster=cluster, name="orders.DLT", is_active=True)


SPRING_HEADERS = {
    "kafka_dlt-exception-fqcn": "com.fasterxml.jackson.core.JsonParseException",
    "kafka_dlt-exception-message": "Unexpected character",
    "kafka_dlt-original-topic": "orders",
    "kafka_dlt-original-partition": "0",
    "kafka_dlt-original-offset": "12",
}

SPRING_HEADER_LIST = encode_headers(raw_headers(SPRING_HEADERS))
