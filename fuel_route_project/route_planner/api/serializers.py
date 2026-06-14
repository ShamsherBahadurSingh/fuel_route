from rest_framework import serializers


class RouteRequestSerializer(serializers.Serializer):
    start = serializers.CharField(
        max_length=300,
        help_text='Starting location within the USA (e.g., "New York, NY")',
    )
    finish = serializers.CharField(
        max_length=300,
        help_text='Destination location within the USA (e.g., "Los Angeles, CA")',
    )

    def validate_start(self, value):
        v = value.strip()
        if not v:
            raise serializers.ValidationError('Start location cannot be empty.')
        return v

    def validate_finish(self, value):
        v = value.strip()
        if not v:
            raise serializers.ValidationError('Finish location cannot be empty.')
        return v

    def validate(self, attrs):
        if attrs.get('start', '').lower() == attrs.get('finish', '').lower():
            raise serializers.ValidationError('Start and finish must be different locations.')
        return attrs
