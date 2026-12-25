from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import AuditEvent


class AuditListView(APIView):
    def get(self, request):
        try:
            limit = min(int(request.query_params.get("limit", 100)), 500)
        except ValueError:
            limit = 100
        events = AuditEvent.objects.all()[:limit]
        return Response(
            [
                {
                    "id": event.id,
                    "actor": event.actor,
                    "action": event.action,
                    "status": event.status,
                    "cluster_id": event.cluster_id,
                    "dlq_topic": event.dlq_topic,
                    "partition": event.partition,
                    "offset": event.offset,
                    "target_topic": event.target_topic,
                    "detail": event.detail,
                    "created_at": event.created_at.isoformat(),
                }
                for event in events
            ]
        )
