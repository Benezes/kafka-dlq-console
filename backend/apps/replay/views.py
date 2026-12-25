from uuid import UUID

from django.conf import settings
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.audit.service import record_event
from apps.clusters.repository import cluster_repository
from apps.common.exceptions import DomainError
from apps.common.validators import validate_coords, validate_flag, validate_topic_name
from apps.replay.engine import execute_replay, preview_replay
from apps.replay.planner import ReplayRequest
from apps.replay.repository import replay_repository
from apps.replay.verification import verify_batch


class ReplayThrottle(UserRateThrottle):
    scope = "replay"


def _cluster_id(data) -> int:
    try:
        return int(data.get("cluster_id"))
    except (TypeError, ValueError) as exc:
        raise DomainError("cluster_id is required") from exc


def _parse_request(data) -> ReplayRequest:
    target_topic = data.get("target_topic")
    return ReplayRequest(
        cluster_id=_cluster_id(data),
        topic=str(data.get("topic") or ""),
        coords=validate_coords(data.get("items"), settings.DLQ_CONSOLE_MAX_BATCH_REPLAY),
        target_topic=None if target_topic is None else str(target_topic),
        force=validate_flag(data, "force"),
        force_reason=str(data.get("force_reason") or ""),
        keep_dlq_headers=validate_flag(data, "keep_dlq_headers"),
        canary=validate_flag(data, "canary"),
    )


class ReplayPreviewView(APIView):
    def post(self, request):
        body = _parse_request(request.data)
        result = preview_replay(body)
        record_event(
            actor=request.user.username,
            action="replay.dry_run",
            status="success",
            cluster_id=body.cluster_id,
            dlq_topic=body.topic,
            target_topic=body.target_topic or "",
            detail={"count": len(body.coords), "blocked": result["blocked"]},
        )
        return Response(result)


class ReplayExecuteView(APIView):
    throttle_classes = [ReplayThrottle]

    def post(self, request):
        body = _parse_request(request.data)
        try:
            result = execute_replay(request.user.username, body)
        except DomainError as exc:
            self._record_rejection(request.user.username, body, exc)
            raise
        for item in result["items"]:
            record_event(
                actor=request.user.username,
                action="replay.execute",
                status=item["status"],
                cluster_id=body.cluster_id,
                dlq_topic=body.topic,
                partition=item["partition"],
                offset=item["offset"],
                target_topic=item["target_topic"],
                detail={
                    "batch_id": result["batch_id"],
                    "canary": body.canary,
                    "target_partition": item["target_partition"],
                    "target_offset": item["target_offset"],
                    "retry_count": item["retry_count"],
                    "headers_removed": item["headers_removed"],
                    "newer_offset": item["newer_offset"],
                    "forced": body.force,
                    "force_reason": body.force_reason if body.force else "",
                    "error": item["error"],
                    "reason": item["error"] or item["status"],
                },
            )
        return Response(result)

    @staticmethod
    def _record_rejection(actor: str, body: ReplayRequest, exc: DomainError) -> None:
        blocked = {(row["partition"], row["offset"]): row for row in exc.details.get("items", [])}
        for partition, offset in body.coords:
            row = blocked.get((partition, offset), {})
            record_event(
                actor=actor,
                action="replay.execute",
                status="error",
                cluster_id=body.cluster_id,
                dlq_topic=body.topic,
                partition=partition,
                offset=offset,
                target_topic=body.target_topic or "",
                detail={
                    "code": exc.code,
                    "message": exc.message,
                    "reason": row.get("reason") or exc.message,
                    "newer_offset": row.get("newer_offset"),
                },
            )


class ReplayBatchListView(APIView):
    def get(self, request):
        cluster = cluster_repository.get(_cluster_id(request.query_params))
        topic = validate_topic_name(request.query_params.get("topic"))
        return Response(
            [
                {
                    "id": str(batch.id),
                    "canary": batch.is_canary,
                    "replayed": batch.replayed,
                    "failed": batch.failed,
                    "actor": batch.actor,
                    "created_at": batch.created_at.isoformat(),
                }
                for batch in replay_repository.recent_batches(cluster, topic)
            ]
        )


class ReplayVerifyView(APIView):
    throttle_classes = [ReplayThrottle]

    def post(self, request, batch_id: UUID):
        result = verify_batch(batch_id)
        record_event(
            actor=request.user.username,
            action="replay.verify",
            status="success",
            cluster_id=result["cluster_id"],
            dlq_topic=result["dlq_topic"],
            detail={name: result[name] for name in ("batch_id", "replayed", "processed", "returned", "pending", "unknown")},
        )
        return Response(result)


class ReplayHistoryView(APIView):
    def get(self, request):
        records = replay_repository.history()
        return Response(
            [
                {
                    "id": row.id,
                    "batch_id": str(row.batch_id) if row.batch_id else None,
                    "cluster_id": row.cluster_id,
                    "dlq_topic": row.dlq_topic,
                    "partition": row.partition,
                    "offset": row.offset,
                    "target_topic": row.target_topic,
                    "target_partition": row.target_partition,
                    "target_offset": row.target_offset,
                    "actor": row.actor,
                    "status": row.status,
                    "forced": row.forced,
                    "force_reason": row.force_reason,
                    "retry_count": row.retry_count,
                    "created_at": row.created_at.isoformat(),
                }
                for row in records
            ]
        )
