ARG IMAGE=containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3
FROM $IMAGE

ARG IPM_VERSION=0.10.11
USER root
RUN mkdir -p /home/irisowner/app && chown irisowner:irisowner /home/irisowner/app
USER irisowner
WORKDIR /home/irisowner/app
COPY --chown=irisowner:irisowner . /home/irisowner/app

# Start IRIS once at build time: unexpire the default passwords, install IPM,
# then let IPM load the module. Its installer downloads the contest data and sets everything up.
RUN curl -fsSL -o /tmp/zpm.xml https://github.com/intersystems/ipm/releases/download/v${IPM_VERSION}/zpm-${IPM_VERSION}.xml \
 && iris start IRIS \
 && iris session IRIS < /home/irisowner/app/iris.script \
 && iris stop IRIS quietly
