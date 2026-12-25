from django.conf import settings
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.service import record_event
from apps.common.exceptions import DomainError
from apps.common.validators import validate_coords
from apps.triage.bulk_repair import apply_group_repair, preview_group_repair
from apps.triage.json_ops import parse_operations
from apps.triage.service import inspect_message, save_repair, scan_topic


def _coords(request) -> tuple[int, str, int, int]:
    try:
        cluster_id = int(request.query_params.get("cluster_id") or request.data.get("cluster_id"))
        topic = str(request.query_params.get("topic") or request.data.get("topic") or "")
        partition = int(request.query_params.get("partition") if request.query_params.get("partition") is not None else request.data.get("partition"))
        offset = int(request.query_params.get("offset") if request.query_params.get("offset") is not None else request.data.get("offset"))
    except (TypeError, ValueError) as exc:
        raise DomainError("cluster_id, topic, partition and offset are required") from exc
    return cluster_id, topic, partition, offset


class TriageScanView(APIView):
    def get(self, request):
        try:
            cluster_id = int(request.query_params.get("cluster_id"))
        except (TypeError, ValueError) as exc:
            raise DomainError("cluster_id is required") from exc
        topic = str(request.query_params.get("topic") or "")
        try:
            page = int(request.query_params.get("page") or 1)
            page_size = int(request.query_params.get("page_size") or 0) or None
        except (TypeError, ValueError) as exc:
            raise DomainError("page and page_size must be integers") from exc
        if page < 1:
            raise DomainError("page must be >= 1")
        if page_size is not None and not (1 <= page_size <= 200):
            raise DomainError("page_size must be between 1 and 200")
        result = scan_topic(cluster_id, topic, page=page, page_size=page_size)
        record_event(
            actor=request.user.username,
            action="triage.scan",
            status="success",
            cluster_id=cluster_id,
            dlq_topic=topic,
            detail={"message_count": result["message_count"], "group_count": result["group_count"]},
        )
        return Response(result)


class MessageInspectView(APIView):
    def get(self, request):
        cluster_id, topic, partition, offset = _coords(request)
        return Response(inspect_message(cluster_id, topic, partition, offset))


class MessageRepairView(APIView):
    def post(self, request):
        cluster_id, topic, partition, offset = _coords(request)
        repaired_payload = request.data.get("repaired_payload")
        repaired_headers = request.data.get("repaired_headers")
        if not isinstance(repaired_payload, str):
            raise DomainError("repaired_payload must be a string")
        repair = save_repair(
            actor=request.user.username,
            cluster_id=cluster_id,
            topic=topic,
            partition=partition,
            offset=offset,
            repaired_payload=repaired_payload,
            repaired_headers=repaired_headers,
        )
        original_len = len(repair.original_payload)
        repaired_len = len(repair.repaired_payload)
        record_event(
            actor=request.user.username,
            action="message.repair",
            status="success",
            cluster_id=cluster_id,
            dlq_topic=topic,
            partition=partition,
            offset=offset,
            detail={
                "payload_changed": repair.original_payload != repair.repaired_payload,
                "headers_changed": repair.original_headers != repair.repaired_headers,
                "original_payload_bytes": original_len,
                "repaired_payload_bytes": repaired_len,
            },
        )
        return Response(
            {
                "partition": repair.partition,
                "offset": repair.offset,
                "repaired_payload": repair.repaired_payload,
                "repaired_headers": repair.repaired_headers,
                "original_preserved": True,
            }
        )


def _group_target(request) -> tuple[int, str, str]:
    try:
        cluster_id = int(request.data.get("cluster_id"))
    except (TypeError, ValueError) as exc:
        raise DomainError("cluster_id is required") from exc
    group_key = request.data.get("group_key")
    if not isinstance(group_key, str) or not group_key:
        raise DomainError("group_key is required")
    return cluster_id, str(request.data.get("topic") or ""), group_key


class GroupRepairPreviewView(APIView):
    def post(self, request):
        cluster_id, topic, group_key = _group_target(request)
        operations = parse_operations(request.data.get("operations"))
        return Response(preview_group_repair(cluster_id, topic, group_key, operations))


class GroupRepairView(APIView):
    def post(self, request):
        cluster_id, topic, group_key = _group_target(request)
        operations = parse_operations(request.data.get("operations"))
        coords = validate_coords(request.data.get("items"), settings.DLQ_CONSOLE_MAX_GROUP_REPAIR)
        result = apply_group_repair(request.user.username, cluster_id, topic, coords, operations)
        record_event(
            actor=request.user.username,
            action="group.repair",
            status="success",
            cluster_id=cluster_id,
            dlq_topic=topic,
            detail={
                **result,
                "group": group_key,
                "operations": [operation.summary for operation in operations],
            },
        )
        return Response(result)
