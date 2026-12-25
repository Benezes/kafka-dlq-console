from apps.clusters.kafka_client import ConfluentKafkaGateway, KafkaGateway, get_gateway, set_gateway


class KafkaGatewayFactory:
    def create(self) -> KafkaGateway:
        return get_gateway()

    def replace(self, gateway: KafkaGateway | None) -> None:
        set_gateway(gateway)

    def default(self) -> KafkaGateway:
        return ConfluentKafkaGateway()


kafka_gateway_factory = KafkaGatewayFactory()
