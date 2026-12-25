from rest_framework import serializers

from apps.clusters.models import Cluster, DlqTopic
from apps.common.validators import validate_bootstrap_servers, validate_header_patterns, validate_topic_name


class ClusterSerializer(serializers.ModelSerializer):
    username = serializers.CharField(write_only=True, required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    ssl_ca = serializers.CharField(write_only=True, required=False, allow_blank=True)
    has_username = serializers.SerializerMethodField()
    has_password = serializers.SerializerMethodField()
    has_ssl_ca = serializers.SerializerMethodField()

    class Meta:
        model = Cluster
        fields = [
            "id",
            "name",
            "bootstrap_servers",
            "security_protocol",
            "sasl_mechanism",
            "username",
            "password",
            "ssl_ca",
            "has_username",
            "has_password",
            "has_ssl_ca",
            "strip_headers",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at", "has_username", "has_password", "has_ssl_ca"]

    def get_has_username(self, obj: Cluster) -> bool:
        return bool(obj.username_encrypted)

    def get_has_password(self, obj: Cluster) -> bool:
        return bool(obj.password_encrypted)

    def get_has_ssl_ca(self, obj: Cluster) -> bool:
        return bool(obj.ssl_ca_encrypted)

    def validate_bootstrap_servers(self, value: str) -> str:
        return validate_bootstrap_servers(value)

    def validate_strip_headers(self, value: list) -> list[str]:
        return validate_header_patterns(value)

    def validate(self, attrs):
        protocol = attrs.get("security_protocol", getattr(self.instance, "security_protocol", Cluster.SecurityProtocol.PLAINTEXT))
        mechanism = attrs.get("sasl_mechanism", getattr(self.instance, "sasl_mechanism", ""))
        if protocol in {Cluster.SecurityProtocol.SASL_PLAINTEXT, Cluster.SecurityProtocol.SASL_SSL} and not mechanism:
            raise serializers.ValidationError({"sasl_mechanism": "Required for SASL protocols"})
        return attrs


class DlqTopicSerializer(serializers.ModelSerializer):
    class Meta:
        model = DlqTopic
        fields = ["id", "cluster", "name", "is_active", "created_at"]
        read_only_fields = ["id", "cluster", "created_at"]

    def validate_name(self, value: str) -> str:
        return validate_topic_name(value)
