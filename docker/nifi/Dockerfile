ARG NIFI_VERSION=2.6.0
FROM apache/nifi:${NIFI_VERSION}

ARG NIFI_VERSION

ADD --chmod=0644 --checksum=sha256:e3019fe902a10c73b2a7903f56d93dd1eb63b96b4db10792a839ff86a54debae \
    https://repo.maven.apache.org/maven2/org/apache/nifi/nifi-hadoop-libraries-nar/${NIFI_VERSION}/nifi-hadoop-libraries-nar-${NIFI_VERSION}.nar \
    /opt/nifi/nifi-current/lib/nifi-hadoop-libraries-nar-${NIFI_VERSION}.nar

ADD --chmod=0644 --checksum=sha256:dd2a2b5dade4fbeae24bb86cd8a65fa501c56d1e46799dec6b35ac50ecf9b0d8 \
    https://repo.maven.apache.org/maven2/org/apache/nifi/nifi-parquet-nar/${NIFI_VERSION}/nifi-parquet-nar-${NIFI_VERSION}.nar \
    /opt/nifi/nifi-current/lib/nifi-parquet-nar-${NIFI_VERSION}.nar
