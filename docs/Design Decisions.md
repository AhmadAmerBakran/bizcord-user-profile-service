# Design decisions

## API gateway

The teaching gateway stays in a separate clone, as requested in week 43. Ocelot loads the source route file from src/Configuration; the generated configuration is not edited. The version in week45 replaces the earlier week43 file and includes the internal route. The gateway is the public entry point on port 8080 and reaches the profile API through host.docker.internal:5194. Keeping the gateway outside the profile application avoids coupling the domain to routing configuration.

Public routes check the Bearer token and the appropriate role and scope. Members use /user-profiles/me, where the downstream user ID comes from the validated sub claim rather than a client supplied ID. The starter removes incoming X-UserId and X-Role headers before populating them from claims. The API also validates the token and checks ownership itself, so a direct HTTP request cannot bypass the policy by forging a header.

## Reliability

The [failure review](../apps/user-profile-microservice/failure-points.md) identifies the actual dependencies of this service. RabbitMQ subscription failure and duplicate delivery were the first two problems addressed. Subscription retries belong in the messaging layer, not in the domain. Delays grow from one second to a maximum of thirty seconds and shutdown cancels the retry. The activity repository tracks processed message IDs under the same lock as the counter update. If publishing the outgoing event fails, replay can publish the result again without incrementing the count twice.

The service has no external HTTP dependency or remote profile database at present. Adding a circuit breaker for a nonexistent call would not solve a real problem. An outbox, durable profile storage and bounded broker operation timeouts remain improvements for deployment; these are not claimed to be implemented.

## East/West security and Vault

The internal profile lookup has its own policy requiring the internal-service role and profile.internal.read scope. Both Ocelot and the receiving API enforce the restriction. The local teaching JWT format is shared between the two processes. It validates the signature and expiration but does not validate a production issuer or audience. The faucet can issue arbitrary exercise claims and must never be deployed as an identity provider.

Vault KV v2 holds the JWT signing key and RabbitMQ connection string when Vault is enabled. The application reads them once, before registering authentication and messaging. It receives a short-lived read-only token at runtime, not the root token. The policy restricts access to the one secret path. Missing or invalid secrets prevent startup. The persistent Vault volume survives a restart, but Vault must be unsealed again. The local HTTP listener is not a production TLS setup.

## Data management

The premium purchase is the selected scenario. The coordinator owns the workflow state and delegates each operation to its participant through the existing IMessageClient. This is orchestration, not a Rebus saga framework. The detailed week 46 task explicitly asks for the existing message client, so the EasyNetQ RabbitMQ adapter stays in use. Choreography would distribute knowledge of the late reversal and compensation across several participants; a coordinator makes that sequence easier to follow.

Saga progress and simulated participant state are stored separately as JSON snapshots. The profile participant changes the actual profile entity using its application service. A delivered notification cannot be unsent. A correction is a new notification, and a provider reversal must not trigger a second refund. If compensation fails, the workflow records AttentionRequired rather than pretending everything was undone. The [workflow](Saga%20Workflow.md) describes the transitions and [week 46 notes](../week46/README.md) explain the limits of single-writer files and in-memory profile state.

## Presentation and logging

The profile application writes console logs. Docker's Fluentd logging driver sends stdout and stderr to a Fluentd container, which prints the records to its own console. This avoids reading Docker's internal filesystem and keeps log shipping separate from the application. The external central log store is optional and is not part of this submission.

GraphQL is a BFF-style presentation layer within the existing API process. HotChocolate resolvers use IUserProfileService, as do the REST controllers. The query layer shapes the same DTO for frontend clients without duplicating business rules or storage. The existing role, scope and ownership checks remain in effect. REST handles writes; the assignment's example mutation is not a separate requirement. The choice to keep GraphQL in the same process avoids adding an extra network dependency for this small service.
