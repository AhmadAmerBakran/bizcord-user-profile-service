# Running the solution

Run commands from the root of this repository unless indicated. Install Docker with Compose, Git, Python 3 and the .NET 8 SDK for the tests. The gateway is built in Docker and uses its own .NET 10 image. The examples use PowerShell on Windows.

The local gateway listens at 8080, the profile service at 5194 when used with the gateway, RabbitMQ at 5672, its management UI at 15672, Vault at 8200 and the Saga coordinator at 8081. Run one profile stack at a time: the standard, Vault and Saga stacks each include a broker and profile instance. Stop the current stack before switching.

## Gateway and profile API

Generate a signing key for this local session. Do not commit it.

```powershell
$env:AUTHENTICATION_PROVIDER_KEY = [guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N")
$env:PROFILE_HTTP_PORT = "5194"
$gateway = "../api-gateway"
git clone https://github.com/patrickstolc/api-gateway.git $gateway
git -C $gateway switch -c user-profile-routes 1af5ca9ecb2da594487839fb90cbe6377f4edcca
Copy-Item week45/api-gateway/ocelot.user-profile.json "$gateway/src/Configuration/ocelot.user-profile.json" -Force
git -C $gateway add src/Configuration/ocelot.user-profile.json
git -C $gateway commit -m "Configure User Profile routes"
docker compose -f apps/user-profile-microservice/docker-compose.yml up --build -d
docker compose -f "$gateway/docker-compose.yml" -f week45/api-gateway/compose.override.yaml up --build -d
```

Wait for both containers to start, then run the HTTP checks:

```powershell
python week45/api-gateway/test_gateway.py
```

If the gateway clone already exists, use it instead of cloning again; make sure it contains the matching teaching revision and only one copy of the profile routes. The commit is local to the gateway. Nothing needs to be pushed to the lecturer's repository. The override injects the same key into Ocelot as the profile API receives. The profile routes use host.docker.internal, not localhost inside the gateway container.

Swagger for the local token faucet is at http://localhost:8080/swagger. The test script creates disposable profiles, requests exercise JWTs and checks both the gateway and direct API. To obtain a token manually:

```powershell
$userId = [guid]::NewGuid().ToString()
$claims = @{ sub = $userId; role = "admin"; scope = "profile.write" }
$writeToken = (Invoke-RestMethod -Method Post -Uri http://localhost:8080/faucet -ContentType "application/json" -Body (@{ claims = $claims } | ConvertTo-Json)).value
$claims.scope = "profile.read"
$readToken = (Invoke-RestMethod -Method Post -Uri http://localhost:8080/faucet -ContentType "application/json" -Body (@{ claims = $claims } | ConvertTo-Json)).value
$body = @{ userId = $userId; displayName = "Demo profile"; bio = "Local exercise" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8080/user-profiles -Headers @{ Authorization = "Bearer $writeToken" } -ContentType "application/json" -Body $body
Invoke-RestMethod -Uri "http://localhost:8080/user-profiles/$userId" -Headers @{ Authorization = "Bearer $readToken" }
```

For a host-based API instead of the standard Compose stack, start only its RabbitMQ service. Set AuthenticationProviderKey to the same key and RabbitMq__ConnectionString to the local broker connection, then run the API on a reachable HTTP address:

```powershell
docker compose -f apps/user-profile-microservice/docker-compose.yml up -d rabbitmq
$env:AuthenticationProviderKey = $env:AUTHENTICATION_PROVIDER_KEY
$env:RabbitMq__ConnectionString = "host=localhost;username=bizcord;password=bizcord"
dotnet run --project apps/user-profile-microservice/src/UserProfile.Api --no-launch-profile --urls http://0.0.0.0:5194
```

Use the host-based alternative only on a trusted local network. Do not run it at the same time as the container profile API.

## Fluentd and GraphQL

With the standard stack running, check the collector:

```powershell
docker compose -f apps/user-profile-microservice/docker-compose.yml logs fluentd
$query = @{ query = "query { myProfile { displayName isPremium } }" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:5194/graphql -Headers @{ Authorization = "Bearer $readToken" } -ContentType "application/json" -Body $query
```

The collector should contain the API startup message. The query uses the profile created above, whose ID matches the token subject. It returns only the requested fields. GraphQL is accessed directly at the profile API; it is not a separate gateway route.

Stop the standard stack before switching:
```powershell
docker compose -f apps/user-profile-microservice/docker-compose.yml down
```

## Vault

Keep the gateway running with the same signing key if desired. Follow the [Vault setup](../week45/vault/README.md) to initialize and unseal Vault, create the KV v2 secret, create a scoped token and start the profile app on 5194. Store the session key in Vault, not in Git. The RabbitMQ secret for the container stack uses host=rabbitmq;username=bizcord;password=bizcord. The test script can then be run against the gateway and Vault-backed API exactly as above.

Stop the Vault stack before using Saga:
```powershell
docker compose -f week45/vault/compose.yaml --profile app down
```
Keep its volume unless you intentionally want to delete the saved secrets.

## Saga demonstration

Keep the gateway running or start it as above. Use the same session key and profile port. The coordinator is exposed only on the local loopback address.

```powershell
$env:PROFILE_HTTP_PORT = "5194"
docker compose -f week46/compose.yaml up --build -d
```

Wait until the broker and API are ready. Create a new authenticated profile with the manual gateway commands above (the previous in-memory profile no longer exists). Then start a purchase using its user ID:
```powershell
$purchase = Invoke-RestMethod -Method Post -Uri http://localhost:8081/sagas/premium -ContentType "application/json" -Body (@{ userId = $userId; amount = 12 } | ConvertTo-Json)
$sagaUrl = "http://localhost:8081/sagas/premium/$($purchase.sagaId)"
Invoke-RestMethod -Uri $sagaUrl
```

Repeat the GET until phase is Completed, then read the profile using the read token. Its isPremium field should be true. Simulate the delayed provider failure:
```powershell
Invoke-RestMethod -Method Post -Uri "$sagaUrl/payment-reversal" -ContentType "application/json" -Body '{"reason":"Settlement rejected"}'
Invoke-RestMethod -Uri $sagaUrl
```

Repeat the GET until phase is Compensated. The profile should now show isPremium=false. The history should include removal, deactivation and correction, without a second refund. For a normal failure, set SUBSCRIPTION_FAIL_STEP=activate before starting the stack (PowerShell: $env:SUBSCRIPTION_FAIL_STEP = "activate"). Create another fresh profile and purchase; the expected phase is Compensated after refund. Clear that variable and recreate the stack before running the successful case again. PAYMENT_FAIL_STEP and NOTIFICATION_FAIL_STEP select corresponding simulated failures; see the week 46 notes.

Stop the demonstration and gateway:
```powershell
docker compose -f week46/compose.yaml down
docker compose -f "$gateway/docker-compose.yml" -f week45/api-gateway/compose.override.yaml down
Remove-Item Env:AUTHENTICATION_PROVIDER_KEY -ErrorAction SilentlyContinue
```

The Saga JSON volumes are retained by default. Use fresh test user IDs for each scenario; profiles are in memory and are cleared when the API restarts.
