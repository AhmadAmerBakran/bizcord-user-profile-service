# Verification

The checks below correspond to the assignment tasks. The local commands give repeatable evidence; GitHub Actions records the automated results for each commit.

## Gateway and security (43 and 45)

Run the [gateway setup](Running%20the%20Solution.md#gateway-and-profile-api), then:

```powershell
python week45/api-gateway/check_config.py
python week45/api-gateway/test_gateway.py
```

The HTTP test compares the authenticated direct lookup with the gateway response, tests POST, GET, PUT and DELETE, checks missing and invalid tokens (401), insufficient roles and scopes (403), and verifies that /me resolves the JWT subject even with a forged header. It checks the internal endpoint both through Ocelot and directly, using a real existing profile to verify successful access rather than relying only on a 404. The new gateway job starts the actual standalone teaching gateway and the real service in Docker. A static route check alone is not a substitute for this test.

## Reliability (44)

Read the [failure review](../apps/user-profile-microservice/failure-points.md). The unit tests simulate subscription failure followed by recovery, cancellation, message redelivery, a failed publish followed by replay and concurrent delivery of the same message ID. The repository counter must not increase twice. An outgoing event may be published again.

## Vault (45)

Use the [Vault instructions](../week45/vault/README.md). Check valid startup, invalid token (403), a read of another path (403), a write attempt with the read-only application token (403), sealed Vault after restart (503) and successful read after unsealing. The CI script week45/vault/test-smoke.sh creates an isolated disposable Vault and performs these checks against a real instance. Do not run that script against a local Vault whose data you need to keep: its cleanup removes the Compose volumes.

## Saga (46)

Read the [workflow diagrams](Saga%20Workflow.md) and use the [demo](Running%20the%20Solution.md#saga-demonstration). The saga tests cover successful purchase, activation/badge/welcome failures, compensation failure, duplicate messages, persisted coordinator state, and delayed reversal. A real RabbitMQ test checks the profile badge before and after compensation, participant state and the absence of a second refund. The full Compose demonstration allows the same workflow to be inspected through the HTTP endpoints and the recorded saga history. Simulated participants do not contact real payment or notification services.

## Sidecar and GraphQL (47)

The Fluentd container should print the API startup message and ordinary application logs. The sidecar smoke test checks the real log path and anonymous REST rejection. The GraphQL integration tests check missing authentication, missing scope, selected fields, owner access, access to another user's profile and admin queries. Use the example in [Running the Solution](Running%20the%20Solution.md#fluentd-and-graphql) for a manual check.

## Run the automated tests

Start a RabbitMQ broker with the local development credentials first. Do not start a second broker if one is already running on 5672.

```powershell
docker compose -f apps/user-profile-microservice/docker-compose.yml up -d rabbitmq
dotnet test apps/user-profile-microservice/tests/UserProfile.UnitTests/UserProfile.UnitTests.csproj --configuration Release
dotnet test apps/user-profile-microservice/tests/UserProfile.ContractTests/UserProfile.ContractTests.csproj --configuration Release
dotnet test apps/user-profile-microservice/tests/UserProfile.IntegrationTests/UserProfile.IntegrationTests.csproj --configuration Release
dotnet test week46/PremiumSagaDemo.Tests/PremiumSagaDemo.Tests.csproj --configuration Release
```

The integration and Saga broker tests require RabbitMQ. The CI workflow also builds the API and Saga images, validates Compose configuration and performs the Vault, Fluentd and Ocelot runtime checks. See [Actions](https://github.com/AhmadAmerBakran/bizcord-user-profile-service/actions) for the actual outcomes. A failing check should be investigated rather than marked as passed in the documentation.
