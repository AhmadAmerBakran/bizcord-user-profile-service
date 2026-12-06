# Kubernetes (week 49)

These steps use the User Profile API from the earlier labs and a disposable Docker Desktop cluster. Run the PowerShell commands from the repository root. Enable Kubernetes in Docker Desktop first. Stop any previous Compose stack that uses ports 8080, 8081, 8082, 5672 or 15672. Do not run these commands against a shared cluster.

## Task 1: Headlamp

```powershell
kubectl config current-context
kubectl get nodes
```

Continue only if this is your local Docker Desktop cluster and its nodes are Ready. If needed, use `kubectl config use-context docker-desktop` and check again.

Install Helm if it is not already available.

```powershell
winget install --id Helm.Helm -e
helm version
helm repo add headlamp https://kubernetes-sigs.github.io/headlamp/
helm repo update
helm upgrade --install headlamp headlamp/headlamp --namespace kube-system
kubectl -n kube-system rollout status deployment/headlamp --timeout=180s
kubectl apply -f week49/headlamp-reader.yml
kubectl -n default auth can-i list pods --as=system:serviceaccount:default:headlamp-reader
kubectl -n default auth can-i get secrets --as=system:serviceaccount:default:headlamp-reader
kubectl -n default auth can-i create deployments --as=system:serviceaccount:default:headlamp-reader
kubectl -n default create token headlamp-reader --duration=1h
```

The permission checks should return yes, no and no. The token is only for local login. Open a separate terminal:

```powershell
kubectl -n kube-system port-forward service/headlamp 8080:80
```

Open http://localhost:8080, sign in with the token and select the default namespace. Compare Pods, Deployments and Services with `kubectl -n default get pods,deployments,services`. Some cluster-wide views will be unavailable. If port 8080 is occupied, use 8081:80 instead. Leave Headlamp installed until the end of Task 3.

## Task 2: RabbitMQ

Check the context again and make sure there is a default StorageClass. Operator 2.23.3 requires cert-manager for its webhooks. The versions below use Kubernetes 1.32–1.35; check `kubectl version` and the [cert-manager compatibility table](https://cert-manager.io/docs/releases/) if your local version differs. Do not reinstall cert-manager if a compatible instance is already running.

```powershell
kubectl config current-context
kubectl get storageclass
kubectl version
kubectl apply -f https://github.com/cert-manager/cert-manager/releases/download/v1.20.5/cert-manager.yaml
kubectl -n cert-manager rollout status deployment/cert-manager --timeout=180s
kubectl -n cert-manager rollout status deployment/cert-manager-cainjector --timeout=180s
kubectl -n cert-manager rollout status deployment/cert-manager-webhook --timeout=180s
kubectl wait --for=condition=Established crd/certificates.cert-manager.io crd/issuers.cert-manager.io --timeout=60s
kubectl apply -f https://github.com/rabbitmq/cluster-operator/releases/download/v2.23.3/cluster-operator.yml
kubectl -n rabbitmq-system wait --for=condition=Ready certificate --all --timeout=180s
kubectl -n rabbitmq-system rollout status deployment/rabbitmq-cluster-operator --timeout=180s
kubectl wait --for=condition=Established crd/rabbitmqclusters.rabbitmq.com --timeout=60s
kubectl -n rabbitmq-system get deployment rabbitmq-cluster-operator -o jsonpath='{.spec.template.spec.containers[*].image}'
kubectl apply -f week49/rabbitmq.yml
kubectl -n default get rabbitmqcluster rabbitmq
kubectl -n default rollout status statefulset/rabbitmq-server --timeout=300s
kubectl -n default wait --for=condition=Ready pod/rabbitmq-server-0 --timeout=180s
kubectl -n default get pods,services,pvc
```

If the StatefulSet has not been created yet, check the operator logs and repeat the rollout check after reconciliation. If the certificate webhook is still starting, wait for the cert-manager deployments and retry the operator apply. If the RabbitMQ admission webhook is not yet ready, retry the RabbitMQ manifest after the operator and its certificates are ready. The operator tag is pinned so repeat runs use the same release. One broker is enough for this lab, not for high availability. Allow enough Docker Desktop CPU, RAM and disk for the operator and its broker.

For troubleshooting:

```powershell
kubectl -n default describe rabbitmqcluster rabbitmq
kubectl -n default describe pod rabbitmq-server-0
kubectl -n default logs rabbitmq-server-0
kubectl -n rabbitmq-system logs deployment/rabbitmq-cluster-operator
```

A Pending PVC usually means storage provisioning has not completed. A Pending Pod may also indicate insufficient resources. Check the events before proceeding.

Read the generated credentials locally in the terminal you will use later for the verification program. Do not share them or include them in screenshots.

```powershell
$user = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl -n default get secret rabbitmq-default-user -o jsonpath='{.data.username}')))
$password = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl -n default get secret rabbitmq-default-user -o jsonpath='{.data.password}')))
```

In another terminal:

```powershell
kubectl -n default port-forward service/rabbitmq 15672:15672
```

Open http://localhost:15672. Use the generated username and password to sign in (inspect the local variables privately if needed). Verify that the broker is running and the PVC is Bound. The API will use the Service DNS name rabbitmq, port 5672 and virtual host /. The operator creates the Secret, and the Deployment reads its username and password with secretKeyRef. No guest account or local host address is used inside the API Pod. Keep the broker running.

## Task 3: User Profile API

Check the context before applying anything. Build from the repository root so the Dockerfile can copy Shared.Contracts.

```powershell
kubectl config current-context
docker build -f apps/user-profile-microservice/Dockerfile -t bizcord-user-profile:lab49 .
```

The manifest uses a local image with pull policy Never. Ensure the image is available on every eligible node according to your Docker Desktop provisioner and image store. For a kind cluster use its documented image load command with the actual cluster name. If the Pod reports ErrImageNeverPull, load the image correctly before proceeding. Alternatively push a tagged image to your registry, set the actual image in deployment.yml and use IfNotPresent. A private registry also requires an image pull Secret.

The API requires its existing signing key configuration even in this local lab. Generate a fresh key for a new deployment, or reuse the local lab key if the Secret already exists. The following creates or updates only the lab Secret. Keep the key in this PowerShell session for the verification program.

```powershell
$env:AuthenticationProviderKey = [guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N")
kubectl -n default create secret generic user-profile-auth --from-literal="signingKey=$env:AuthenticationProviderKey" --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f week49/deployment.yml
kubectl apply -f week49/service.yml
kubectl -n default rollout status deployment/user-profile --timeout=180s
kubectl -n default get pods -l app=user-profile
kubectl -n default get service user-profile
kubectl -n default get endpointslices -l kubernetes.io/service-name=user-profile
```

If the signing key is changed on an existing deployment, run `kubectl -n default rollout restart deployment/user-profile` and wait for the rollout again.

The application currently stores profiles, activity and premium badge state in memory. Running three replicas would split that state and let competing consumers process events against different copies. For that reason this manifest starts one replica and uses Recreate to avoid overlapping instances during updates. Data is lost when the Pod is replaced. Three replicas should only be used after shared persistence and safe concurrent message processing have been implemented. TCP probes check the actual HTTP listener; they do not prove that the broker is reachable.

The existing application reads RabbitMq:ConnectionString, not the separate example keys. Kubernetes expands the earlier environment variables into RabbitMq__ConnectionString. The Service and Deployment use the same app label, and the Service maps port 80 to the API's actual listener on 8080.

In separate terminals keep these running:

```powershell
kubectl -n default port-forward service/user-profile 8082:80
```

```powershell
kubectl -n default port-forward service/rabbitmq 5672:5672
```

In the terminal containing the signing key and broker credentials from above, run:

```powershell
$env:RabbitMq__ConnectionString = "host=127.0.0.1;port=5672;virtualHost=/;username=$user;password=$password"
kubectl -n default logs deployment/user-profile --tail=100
dotnet run --project week49/Verification/Verification.csproj --configuration Release
```

The API logs should show a successful MessagePostedEvent subscription before running the check. The program uses a local signed JWT to create and read a profile through the forwarded Service, checks anonymous access is refused, publishes MessagePostedEvent using the real shared contract and waits for the matching UserProfileActivityUpdatedEvent from the deployed API. It does not start a second API or a fake message handler. It removes the temporary profile. A successful run must show both HTTP and RabbitMQ results. In the management UI inspect the consumer queue and exchanges; the unique verification subscription queue can be deleted after the program exits if it remains. The local port-forward tests connectivity, not load balancing.

Return to Headlamp and compare the default namespace with:

```powershell
kubectl -n default get pods,deployments,services
```

For errors:

```powershell
kubectl -n default describe deployment user-profile
kubectl -n default logs deployment/user-profile --all-containers=true --tail=100
kubectl -n default get events --sort-by=.metadata.creationTimestamp
```

For ImagePullBackOff check the tag and registry credentials; for ErrImageNeverPull check local image availability. For CrashLoopBackOff inspect the logs and Secrets. For missing endpoints compare selectors, Pod readiness and namespace. For connection failures check the listener, target port, broker name and generated credentials.

The Deployment describes the desired Pods and manages their replacement through a ReplicaSet. The Service gives them a stable internal address and uses their labels to select endpoints.

## Finish

Record the actual operator tag, Ready Pod and endpoint output, HTTP and message check results, and dashboard inspection before cleaning up. Do not record tokens or credentials. The cluster checks in this guide are expected results, not a record of a completed run.

Stop the port-forward commands with Ctrl+C. Remove only the lab resources after verification:

```powershell
kubectl delete -f week49/service.yml -f week49/deployment.yml
kubectl -n default delete secret user-profile-auth
kubectl delete -f week49/headlamp-reader.yml
helm uninstall headlamp --namespace kube-system
Remove-Item Env:AuthenticationProviderKey, Env:RabbitMq__ConnectionString -ErrorAction SilentlyContinue
Remove-Variable user,password -ErrorAction SilentlyContinue
```

Delete the RabbitMQ cluster with `kubectl delete -f week49/rabbitmq.yml` only if its data is no longer needed. Check retained PVCs/PVs and remove them deliberately rather than wiping other volumes. Keep the operator and cert-manager if another lab uses them. Do not remove their CRDs or namespace indiscriminately.

The [Kubernetes lab workflow](../.github/workflows/kubernetes.yml) runs the same manifests in a temporary kind cluster and checks the reader permissions, broker storage and authenticated management API, Service endpoints and the HTTP and AMQP verification program. The visual dashboard checks still need to be done on Docker Desktop.

References: [cert-manager installation](https://cert-manager.io/docs/installation/kubectl/), [Headlamp](https://headlamp.dev/docs/latest/installation/in-cluster/), [RabbitMQ operator quickstart](https://www.rabbitmq.com/kubernetes/operator/quickstart-operator), [Services](https://kubernetes.io/docs/concepts/services-networking/service/), [Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/).
