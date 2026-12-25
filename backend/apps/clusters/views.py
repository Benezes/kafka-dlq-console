from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.service import record_event
from apps.clusters.factory import kafka_gateway_factory
from apps.clusters.models import Cluster
from apps.clusters.repository import cluster_repository, dlq_topic_repository
from apps.clusters.serializers import ClusterSerializer, DlqTopicSerializer
from apps.common.encryption import encrypt_secret
from apps.common.exceptions import DomainError
from apps.licensing.service import enforce_cluster_limit, enforce_topic_limit


def _apply_secrets(cluster: Cluster, data: dict) -> None:
    if "username" in data:
        cluster.username_encrypted = encrypt_secret(data.get("username") or "")
    if "password" in data:
        cluster.password_encrypted = encrypt_secret(data.get("password") or "")
    if "ssl_ca" in data:
        cluster.ssl_ca_encrypted = encrypt_secret(data.get("ssl_ca") or "")


class ClusterListCreateView(APIView):
    def get(self, request):
        return Response(ClusterSerializer(cluster_repository.list(), many=True).data)

    def post(self, request):
        enforce_cluster_limit(cluster_repository.count())
        serializer = ClusterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        cluster = Cluster(
            name=serializer.validated_data["name"],
            bootstrap_servers=serializer.validated_data["bootstrap_servers"],
            security_protocol=serializer.validated_data.get("security_protocol", Cluster.SecurityProtocol.PLAINTEXT),
            sasl_mechanism=serializer.validated_data.get("sasl_mechanism", ""),
            strip_headers=serializer.validated_data.get("strip_headers", []),
        )
        _apply_secrets(cluster, request.data)
        cluster_repository.save(cluster)
        record_event(
            actor=request.user.username,
            action="cluster.create",
            status="success",
            cluster_id=cluster.id,
            detail={"name": cluster.name, "protocol": cluster.security_protocol},
        )
        return Response(ClusterSerializer(cluster).data, status=201)


class ClusterDetailView(APIView):
    def get(self, request, cluster_id: int):
        return Response(ClusterSerializer(cluster_repository.get(cluster_id)).data)

    def patch(self, request, cluster_id: int):
        cluster = cluster_repository.get(cluster_id)
        serializer = ClusterSerializer(cluster, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        for field in ("name", "bootstrap_servers", "security_protocol", "sasl_mechanism", "strip_headers"):
            if field in serializer.validated_data:
                setattr(cluster, field, serializer.validated_data[field])
        _apply_secrets(cluster, request.data)
        cluster_repository.save(cluster)
        record_event(
            actor=request.user.username,
            action="cluster.update",
            status="success",
            cluster_id=cluster.id,
            detail={"name": cluster.name},
        )
        return Response(ClusterSerializer(cluster).data)

    def delete(self, request, cluster_id: int):
        cluster = cluster_repository.get(cluster_id)
        record_event(
            actor=request.user.username,
            action="cluster.delete",
            status="success",
            cluster_id=cluster.id,
            detail={"name": cluster.name},
        )
        cluster_repository.delete(cluster)
        return Response(status=204)


class ClusterTestView(APIView):
    def post(self, request, cluster_id: int):
        cluster = cluster_repository.get(cluster_id)
        try:
            result = kafka_gateway_factory.create().ping(cluster)
        except DomainError:
            raise
        except Exception as exc:
            record_event(
                actor=request.user.username,
                action="cluster.test",
                status="error",
                cluster_id=cluster.id,
                detail={"error": type(exc).__name__},
            )
            raise DomainError("Unable to connect to the cluster", status_code=502, code="kafka_unavailable") from exc
        record_event(
            actor=request.user.username,
            action="cluster.test",
            status="success",
            cluster_id=cluster.id,
            detail=result,
        )
        return Response({"ok": True, **result})


class ClusterTopicsView(APIView):
    def get(self, request, cluster_id: int):
        cluster = cluster_repository.get(cluster_id)
        try:
            topics = kafka_gateway_factory.create().list_topics(cluster)
        except Exception as exc:
            raise DomainError("Unable to list topics", status_code=502, code="kafka_unavailable") from exc
        return Response({"topics": topics})


class DlqTopicListCreateView(APIView):
    def get(self, request, cluster_id: int):
        cluster_repository.get(cluster_id)
        return Response(DlqTopicSerializer(dlq_topic_repository.list_for_cluster(cluster_id), many=True).data)

    def post(self, request, cluster_id: int):
        cluster = cluster_repository.get(cluster_id)
        serializer = DlqTopicSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        is_active = serializer.validated_data.get("is_active", True)
        if is_active:
            enforce_topic_limit(dlq_topic_repository.active_count())
        topic = dlq_topic_repository.create(
            cluster=cluster,
            name=serializer.validated_data["name"],
            is_active=is_active,
        )
        record_event(
            actor=request.user.username,
            action="dlq_topic.create",
            status="success",
            cluster_id=cluster.id,
            dlq_topic=topic.name,
        )
        return Response(DlqTopicSerializer(topic).data, status=201)
