# Compulsory assignment 2

This is the submission for week 48 of System Integration. It builds on the User Profile service from the previous weeks. The gateway remains a separate teaching repository; the route configuration and the checks needed to reproduce our work are included here.

## Where to start

Read [Running the Solution](Running%20the%20Solution.md) for the local setup and [Verification](Verification.md) for the checks. [Design Decisions](Design%20Decisions.md) explains why the features were implemented where they were. The original [architecture](architecture.md) describes the service boundaries.

| Week | Task | Implementation and notes |
| --- | --- | --- |
| 43 | Routing | [Ocelot routes](../week45/api-gateway/ocelot.user-profile.json), [running guide](Running%20the%20Solution.md#gateway-and-profile-api) |
| 43 | Authentication and authorization | [Gateway tests](../week45/api-gateway/test_gateway.py), [security policies](../apps/user-profile-microservice/src/UserProfile.Api/Configuration/ProfileSecurityExtensions.cs) |
| 44 | Identify failure points | [Failure review](../apps/user-profile-microservice/failure-points.md) |
| 44 | Implement reliability measures | [Retry policy](../apps/user-profile-microservice/src/UserProfile.Api/Messaging/SubscriptionRetryPolicy.cs), [activity repository](../apps/user-profile-microservice/src/UserProfile.Infrastructure/Repositories/InMemoryUserMessageActivityRepository.cs) |
| 45 | East/West security | [Internal controller](../apps/user-profile-microservice/src/UserProfile.Api/Controllers/InternalUserProfilesController.cs), [gateway configuration](../week45/api-gateway/ocelot.user-profile.json) |
| 45 | Vault | [Vault setup](../week45/vault/README.md), [startup configuration](../apps/user-profile-microservice/src/UserProfile.Api/Configuration/VaultConfiguration.cs) |
| 46 | Saga scenario | [Saga Workflow](Saga%20Workflow.md) |
| 46 | Saga implementation | [Coordinator](../week46/PremiumSagaDemo/PremiumSagaCoordinator.cs), [shared messages](../packages/Shared.Contracts/Sagas/PremiumSagaMessages.cs), [demo](../week46/README.md) |
| 47 | Logging sidecar | [Compose](../apps/user-profile-microservice/docker-compose.yml), [Fluentd configuration](../apps/user-profile-microservice/fluentd/fluent.conf) |
| 47 | GraphQL presentation | [ProfileQuery](../apps/user-profile-microservice/src/UserProfile.Api/GraphQL/ProfileQuery.cs), [week 47 notes](../week47/README.md) |

The [CI workflow](../.github/workflows/ci.yml) runs the existing tests, the Vault and Fluentd smoke tests, and the real gateway checks. The [Actions page](https://github.com/AhmadAmerBakran/bizcord-user-profile-service/actions) contains the actual run results; the instructions do not assume a check passed until the run succeeds.

The profile service uses in-memory data for the course. The payment, subscription and notification participants are local simulations. No external payment is made or email sent. This is a teaching setup, not a production deployment.
