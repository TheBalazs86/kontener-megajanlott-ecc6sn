\# Two-Tier Web Application with Nginx, Python, Kubernetes HPA and Helm



\*\*Neptun code / Namespace:\*\* `ecc6sn`  

\*\*Helm Chart name:\*\* `ecc6snHW`  

\*\*Docker Hub repository:\*\* `dombalazs/python-homework` (`1.0`, `2.0`)



\---



\## 1. Application Overview



This project implements and deploys a cloud-native, two-tier web application on a multi-node Kubernetes cluster using Docker, Kubernetes manifests, Horizontal Pod Autoscaling (HPA), and Helm:



1\. \*\*Nginx Frontend (`nginx-frontend`)\*\*: Serves a static HTML user interface and acts as a reverse proxy, forwarding API requests (`/api/\*` and `/health`) to the internal Python backend Service via Kubernetes DNS. Its HTML page and proxy configuration are externalized in a `ConfigMap`.

2\. \*\*Python Backend (`python-backend`)\*\*: A Flask-based HTTP API service (`APP\_MODE=server`) exposing `/api/message`, `/api/info`, `/api/compute`, and `/health`. It performs CPU-intensive prime number calculations on `/api/compute` to generate measurable CPU load and dynamically reports its container hostname.

3\. \*\*Python Load Generator (`python-load-generator`)\*\*: Uses the \*\*exact same Docker image\*\* as the backend, switched via `APP\_MODE=load-generator`. It reads workload parameters (`BACKEND\_URL`, `REQUEST\_INTERVAL`, `COMPUTE\_DURATION`, `CONCURRENT\_REQUESTS`) from a `ConfigMap` and sends concurrent HTTP requests to `http://python-backend:5000/api/compute` using `ThreadPoolExecutor`.



\---



\## 2. Architecture



```text

+-----------------------+

|   Browser / Client    |

+-----------+-----------+

&#x20;           |  HTTP (NodePort :31234)

&#x20;           v

+-----------------------+       +---------------------------+

|  Service: NodePort    |       | ConfigMap: nginx-config   |

|  nginx-frontend (:80) |       | (index.html, nginx.conf)  |

+-----------+-----------+       +-------------+-------------+

&#x20;           |                                 | mounted

&#x20;           v                                 v

+-----------------------------------------------------------+

| Deployment: nginx-frontend (1 replica)                    |

|   /          -> serves static index.html                  |

|   /api/\*     -> proxy\_pass http://python-backend:5000     |

|   /health    -> proxy\_pass http://python-backend:5000     |

+---------------------------+-------------------------------+

&#x20;                           |  Kubernetes Service DNS

&#x20;                           v

+-----------------------------------------------------------+

| Service: ClusterIP - python-backend (:5000)               |

+---------------------------+-------------------------------+

&#x20;                           |  Load-balanced traffic

&#x20;           +---------------+---------------+

&#x20;           v                               v

+-----------------------+       +-----------------------+

| Pod: python-backend   |  ...  | Pod: python-backend   |   <-- Scaled by HPA

| (APP\_MODE=server)     |       | (2 to 5 replicas)     |       (target: 50% CPU)

+-----------------------+       +-----------------------+

&#x20;           ^

&#x20;           |  Concurrent HTTP requests (/api/compute)

+-----------+-----------------------------------------------+

| Deployment: python-load-generator (1 replica)             |

| (Same image, APP\_MODE=load-generator)                     |

+---------------------------+-------------------------------+

&#x20;                           ^ envFrom

&#x20;                           |

&#x20;           +---------------+---------------+

&#x20;           | ConfigMap:                    |

&#x20;           | load-generator-config         |

&#x20;           +-------------------------------+

```



All resources run inside the dedicated `ecc6sn` namespace.



\---



\## 3. Docker Image Creation



A single `Dockerfile` builds the Python image supporting both operating modes (`server` and `load-generator`) selected through the `APP\_MODE` environment variable.



```bash

\# Build and push initial v1.0 image

docker build -t dombalazs/python-homework:1.0 ./python-app

docker push dombalazs/python-homework:1.0



\# Build and push updated v2.0 image (for rolling update test)

docker build -t dombalazs/python-homework:2.0 ./python-app

docker push dombalazs/python-homework:2.0

```



\---



\## 4. Kubernetes Deployment (Raw Manifests)



Before packaging the application into Helm, all components were created and verified using declarative YAML manifests in `k8s/`:



```bash

kubectl create namespace ecc6sn

kubectl apply -f k8s/

kubectl get all,hpa,cm -n ecc6sn

```



Manifest files included in `k8s/`:

\- `nginx-configmap.yaml`, `nginx-deployment.yaml`, `nginx-service.yaml`

\- `python-deployment.yaml`, `python-service.yaml`, `python-hpa.yaml`

\- `load-generator-configmap.yaml`, `load-generator-deployment.yaml`



\---



\## 5. Load Generation



The load generator runs as an independent Deployment (`python-load-generator`) configured via `load-generator-config`:



| Parameter | Description | Initial Value |

| :--- | :--- | :--- |

| `BACKEND\_URL` | Internal Kubernetes Service URL of the Python backend | `http://python-backend:5000` |

| `REQUEST\_INTERVAL` | Delay between concurrent request batches (seconds) | `1` |

| `COMPUTE\_DURATION` | Duration of prime calculation per request (seconds) | `5` |

| `CONCURRENT\_REQUESTS` | Number of parallel worker threads per batch | `3` |



\### Load Experiments



Three workload levels were tested by updating `load-generator-config` and restarting the Deployment (`kubectl rollout restart deployment/python-load-generator -n ecc6sn`):



1\. \*\*Low Load\*\* (`REQUEST\_INTERVAL=15`, `COMPUTE\_DURATION=1`, `CONCURRENT\_REQUESTS=1`): Backend CPU utilization dropped to `1%–26%` (well below the `50%` HPA target), keeping the backend at the minimum `2` replicas.

2\. \*\*Medium Load\*\* (`REQUEST\_INTERVAL=4`, `COMPUTE\_DURATION=2`, `CONCURRENT\_REQUESTS=2`): Backend Pod CPU consumption rose to `107m` and `163m`.

3\. \*\*High Load\*\* (`REQUEST\_INTERVAL=1`, `COMPUTE\_DURATION=10`, `CONCURRENT\_REQUESTS=10`): Backend CPU utilization exceeded `50%` (`52%/50%` across 5 pods; peak `429%/50%` on 2 pods), triggering HPA scale-up to the maximum of `5` replicas.



\---



\## 6. Resource Management



All three Deployments enforce CPU and memory requests and limits:



| Component | CPU Request | CPU Limit | Memory Request | Memory Limit |

| :--- | :--- | :--- | :--- | :--- |

| `python-backend` | `100m` | `500m` | `128Mi` | `256Mi` |

| `nginx-frontend` | `50m` | `250m` | `64Mi` | `128Mi` |

| `python-load-generator` | `50m` | `200m` | `64Mi` | `128Mi` |



\### Theoretical Questions \& Explanations (Section 5)



1\. \*\*What is the difference between CPU requests and CPU limits?\*\*  

&#x20;  - A \*\*CPU request\*\* is the guaranteed minimum amount of CPU resources reserved for a container on a node; the Kubernetes scheduler uses requests to decide which node has enough capacity to place the Pod. A \*\*CPU limit\*\* is the hard upper ceiling on how much CPU time a container is allowed to consume.

2\. \*\*What happens when a container tries to consume more CPU than its limit?\*\*  

&#x20;  - CPU is a compressible resource. The Linux kernel (via CFS quota) \*\*throttles\*\* the container's CPU time so it cannot exceed its limit. The container slows down, \*\*but it is not killed or restarted\*\*.

3\. \*\*What happens when a container exceeds its memory limit?\*\*  

&#x20;  - Memory is an incompressible resource. If a container tries to allocate more memory than its limit, the Linux kernel's Out-Of-Memory (OOM) killer terminates the container process (`OOMKilled`, exit code 137), and Kubernetes restarts the container according to its `restartPolicy`.

4\. \*\*Why are CPU requests important for HPA?\*\*  

&#x20;  - When using percentage-based CPU utilization (`target.type: Utilization`), HPA calculates current utilization as:  

&#x20;    $$\\text{Utilization (\\%)} = \\frac{\\text{Current CPU usage (millicores)}}{\\text{CPU request (millicores)}} \\times 100$$  

&#x20;    Without a defined CPU request on the container, the HPA cannot compute a percentage and will fail to scale (`<unknown>` metric).

5\. \*\*Which component should consume most of the CPU during the high-load experiment?\*\*  

&#x20;  - The \*\*`python-backend`\*\* Pods consume the vast majority of CPU, because they execute the CPU-intensive prime number calculation loops, whereas Nginx and the load generator spend most of their time waiting on network I/O.



\---



\## 7. Horizontal Pod Autoscaling (HPA)



The HPA (`python-hpa`, `autoscaling/v2`) targets `Deployment/python-backend` with `minReplicas: 2`, `maxReplicas: 5`, and `averageUtilization: 50%`.



\### Relationship Between CPU Requests, CPU Utilization, and HPA Scaling (Section 6.2)



Each `python-backend` Pod has a CPU request of `100m`. Therefore, the `50%` target threshold corresponds to \*\*`50m` of CPU usage per Pod\*\*. The HPA controller queries `metrics-server` every 15 seconds and computes the desired replica count using:



$$\\text{Desired Replicas} = \\left\\lceil \\text{Current Replicas} \\times \\frac{\\text{Current Average CPU Utilization}}{\\text{Target Utilization (50\\%)}} \\right\\rceil$$



\- When average CPU usage exceeds `50m`/Pod (`>50%`), HPA scales out (`2 -> 4 -> 5`), but strictly caps the replica count at `maxReplicas: 5`.

\- When load decreases and utilization drops below `50%`, HPA waits for the default 5-minute stabilization window to prevent flapping, then scales back down to `minReplicas: 2`.



\### Scaling Experiments Summary



\- \*\*Experiment A (Minimum replicas)\*\*: Under Low Load (`1%–26%` CPU), `python-backend` stabilized at `2` replicas.

\- \*\*Experiment B (Scale up)\*\*: Under High Load, CPU jumped above `50%`, and HPA scaled `python-backend` from `2 -> 4 -> 5` replicas without exceeding `5`.

\- \*\*Experiment C (Scale down)\*\*: Returning to Low Load reduced CPU utilization to `1%–20%`, and HPA scaled down from `5 -> 4 -> 2` replicas.



\---



\## 8. Fault Tolerance



Manual Pod deletion tests were conducted on both `python-backend` and `nginx-frontend`:

\- Deleting `python-backend-f4484589b-llgcb` immediately triggered the ReplicaSet to schedule replacement Pod `python-backend-f4484589b-lsdh4`.

\- Deleting `nginx-frontend-568c95d84-sd6sj` immediately triggered replacement Pod `nginx-frontend-568c95d84-jkkwq`.

\- Subsequent HTTP requests through `http://<NODE-IP>:31234/api/message` succeeded without interruption.



\### Theoretical Questions \& Explanations (Section 7.3)



1\. \*\*What is the role of a Deployment?\*\*  

&#x20;  - A Deployment provides declarative lifecycle management for stateless applications, managing ReplicaSets to support rolling updates, rollbacks, and scaling.

2\. \*\*What is the role of a ReplicaSet?\*\*  

&#x20;  - A ReplicaSet continuously monitors the cluster state and ensures that a specified number of identical Pod replicas matching its label selector are running at any given time.

3\. \*\*What is the role of a Service?\*\*  

&#x20;  - A Service provides a stable virtual IP address (`ClusterIP` or `NodePort`) and internal DNS name that routes and load-balances traffic across healthy backend Pods matching its selector, decoupling clients from ephemeral Pod IPs.

4\. \*\*Why does deleting a Pod not permanently break the application?\*\*  

&#x20;  - Because Pods are managed by a ReplicaSet (owned by a Deployment). As soon as a Pod is deleted, the ReplicaSet detects that the actual replica count is below the desired count and immediately creates a new replacement Pod, while the Service automatically updates its endpoints.

5\. \*\*What happens to the HPA replica count when a Python Pod is deleted?\*\*  

&#x20;  - The HPA's `desiredReplicas` target remains unchanged during the brief Pod replacement window; the ReplicaSet immediately restores the count back to the HPA-mandated replica number. Once the new Pod starts, HPA continues evaluating average CPU utilization across all active replicas.



\---



\## 9. Helm Chart and Automated Deployment



All Kubernetes resources are packaged into the `ecc6snHW` Helm chart under `helm/webapp/`, parameterized through `helm/webapp/values.yaml`.



\### Helm Commands \& Automation (`deploy.sh`)



```bash

\# Validate chart syntax

helm lint ./helm/webapp



\# Render Kubernetes manifests locally

helm template webapp ./helm/webapp --namespace ecc6sn



\# Install or upgrade via automated deployment script

./deploy.sh



\# Inspect release

helm list -n ecc6sn

helm status webapp -n ecc6sn

helm get values webapp -n ecc6sn



\# Uninstall release

helm uninstall webapp -n ecc6sn

```



\### Uninstall Behavior Explanation (Section 9.5.F)



When running `helm uninstall webapp -n ecc6sn`:

\- \*\*Removed resources\*\*: Helm deletes all Kubernetes objects created by the chart release (`python-backend` Deployment \& Service, `python-hpa` HPA, `nginx-frontend` Deployment \& NodePort Service, `nginx-config` ConfigMap, `python-load-generator` Deployment, and `load-generator-config` ConfigMap) along with the Helm release history secret.

\- \*\*Namespace state\*\*: The `ecc6sn` namespace itself (and its default `kube-root-ca.crt` ConfigMap) \*\*is NOT deleted\*\*, because it was created via `--create-namespace` rather than as a template resource inside the chart. Running `./deploy.sh` afterward cleanly reinstalls the entire application into `ecc6sn`.



\---



\## 10. Test Results



\### Verification Matrix (Section 10.1)



| No. | Test Scenario | Result |

| :--- | :--- | :--- |

| 1 | Access the frontend (`/` via NodePort `31234`) | \*\*PASS\*\* — Nginx returned the HTML page |

| 2 | Call `/api/message` | \*\*PASS\*\* — Returned JSON `{"application":"Kubernetes homework","message":"Hello from Python!"}` |

| 3 | Call `/api/info` repeatedly | \*\*PASS\*\* — Load-balanced across `python-backend-f4484589b-llgcb` and `python-backend-f4484589b-wjw4t` |

| 4 | Call `/api/compute?seconds=2` | \*\*PASS\*\* — Executed prime calculation (`2.01s`, `result: 28495`) |

| 5 | Inspect backend replicas | \*\*PASS\*\* — 2 Python backend Pods running initially |

| 6 | Inspect resource consumption | \*\*PASS\*\* — CPU \& memory metrics collected via `kubectl top pods -n ecc6sn` |

| 7 | Increase load-generator workload | \*\*PASS\*\* — CPU usage rose from `1–33m` (Low) to `107–163m` (Medium) to `231–492m`/Pod (High) |

| 8 | Observe HPA scale-up | \*\*PASS\*\* — Scaled `2 -> 4 -> 5` replicas (`cpu: 52%/50%`), capped at `5` |

| 9 | Reduce generated load | \*\*PASS\*\* — Scaled down `5 -> 4 -> 2` replicas after stabilization window |

| 10 | Delete a Python Pod | \*\*PASS\*\* — `llgcb` deleted; `lsdh4` automatically created |

| 11 | Delete the Nginx Pod | \*\*PASS\*\* — `sd6sj` deleted; `jkkwq` automatically created; app remained accessible |

| 12 | Change a ConfigMap | \*\*PASS\*\* — Updated Nginx HTML title (`v2 - ConfigMap Updated`) without rebuilding image |

| 13 | Upgrade Python image (`1.0` -> `2.0`) | \*\*PASS\*\* — Rolling update to `dombalazs/python-homework:2.0` (`Hello from Python v2.0!`) |

| 14 | Deploy using Helm (`./deploy.sh`) | \*\*PASS\*\* — All 8 resources deployed cleanly in `ecc6sn` |

| 15 | Upgrade using Helm (`values.yaml`) | \*\*PASS\*\* — Changed `requestInterval: 1 -> 10`, upgraded to `REVISION: 3`, verified in logs |

| 16 | Uninstall using Helm | \*\*PASS\*\* — `helm uninstall webapp -n ecc6sn` removed release resources; reinstalled cleanly with `./deploy.sh` |



\---



\### Terminal Outputs



\#### A. Working Nginx Frontend, Backend Communication \& Multiple Backend Hostnames



```text

$ kubectl get pods -n ecc6sn

NAME                             READY   STATUS    RESTARTS   AGE

nginx-frontend-568c95d84-sd6sj   1/1     Running   0          8m55s

python-backend-f4484589b-llgcb   1/1     Running   0          8m55s

python-backend-f4484589b-wjw4t   1/1     Running   0          8m55s



$ curl -s \[http://10.254.0.88:31234/](http://10.254.0.88:31234/) | head -n 12

<!DOCTYPE html>

<html lang="hu">

<head>

&#x20;   <meta charset="UTF-8">

&#x20;   <title>Kubernetes Homework - Two-Tier App</title>

...



$ curl -s \[http://10.254.0.88:31234/api/message](http://10.254.0.88:31234/api/message)

{"application":"Kubernetes homework","message":"Hello from Python!"}



$ curl -s \[http://10.254.0.88:31234/api/info](http://10.254.0.88:31234/api/info)

{"hostname":"python-backend-f4484589b-llgcb","version":"1.0"}



$ curl -s \[http://10.254.0.88:31234/api/info](http://10.254.0.88:31234/api/info)

{"hostname":"python-backend-f4484589b-wjw4t","version":"1.0"}



$ curl -s "\[http://10.254.0.88:31234/api/compute?seconds=2](http://10.254.0.88:31234/api/compute?seconds=2)"

{"calculation":"prime numbers","execution time":2.01,"hostname":"python-backend-f4484589b-wjw4t","result":28495}



$ curl -s \[http://10.254.0.88:31234/health](http://10.254.0.88:31234/health)

{"status":"healthy"}

```



\#### B. CPU Consumption During Load Generation (`kubectl top pods` \& `kubectl top nodes`)



```text

\# Medium Load (REQUEST\_INTERVAL=4, COMPUTE\_DURATION=2, CONCURRENT\_REQUESTS=2)

$ kubectl top pods -n ecc6sn

NAME                                     CPU(cores)   MEMORY(bytes)

nginx-frontend-568c95d84-sd6sj           0m           7Mi

python-backend-f4484589b-llgcb           107m         27Mi

python-backend-f4484589b-wjw4t           163m         27Mi

python-load-generator-5664676d74-2nghf   3m           27Mi



\# High Load (REQUEST\_INTERVAL=1, COMPUTE\_DURATION=10, CONCURRENT\_REQUESTS=10)

$ kubectl top pods -n ecc6sn

NAME                                     CPU(cores)   MEMORY(bytes)

nginx-frontend-568c95d84-sd6sj           0m           7Mi

python-backend-f4484589b-llgcb           231m         28Mi

python-backend-f4484589b-ntxq8           335m         27Mi

python-backend-f4484589b-pmt65           459m         27Mi

python-backend-f4484589b-t5mwv           492m         27Mi

python-backend-f4484589b-wjw4t           315m         27Mi

python-load-generator-564dfcb857-b29b8   5m           28Mi



$ kubectl top nodes

NAME     CPU(cores)   CPU%   MEMORY(bytes)   MEMORY%

master   879m         21%    2096Mi          26%

node-1   3444m        43%    2985Mi          18%

node-2   793m         19%    2452Mi          31%

node-3   2664m        33%    2925Mi          18%

node-4   1339m        33%    2393Mi          30%

```



\#### C. HPA Scale-Up (`2 -> 5`) and Scale-Down (`5 -> 2`)



```text

$ kubectl describe hpa python-hpa -n ecc6sn | tail -n 15

Max replicas:                                          5

Deployment pods:                                       5 current / 5 desired

Conditions:

&#x20; Type            Status  Reason            Message

&#x20; ----            ------  ------            -------

&#x20; AbleToScale     True    ReadyForNewScale  recommended size matches current size

&#x20; ScalingActive   True    ValidMetricFound  the HPA was able to successfully calculate a replica count from cpu resource utilization (percentage of request)

&#x20; ScalingLimited  True    TooManyReplicas   the desired replica count is more than the maximum replica count

Events:

&#x20; Type    Reason             Age                  From                       Message

&#x20; ----    ------             ----                 ----                       -------

&#x20; Normal  SuccessfulRescale  11m                  horizontal-pod-autoscaler  New size: 4; reason: All metrics below target

&#x20; Normal  SuccessfulRescale  9m11s                horizontal-pod-autoscaler  New size: 2; reason: All metrics below target

&#x20; Normal  SuccessfulRescale  2m39s (x2 over 16m)  horizontal-pod-autoscaler  New size: 4; reason: cpu resource utilization (percentage of request) above target

&#x20; Normal  SuccessfulRescale  2m24s (x2 over 16m)  horizontal-pod-autoscaler  New size: 5; reason: cpu resource utilization (percentage of request) above target



\# Scale-down watch output under Low Load:

$ kubectl get hpa -n ecc6sn -w

NAME         REFERENCE                   TARGETS       MINPODS   MAXPODS   REPLICAS   AGE

python-hpa   Deployment/python-backend   cpu: 8%/50%   2         5         5          4m12s

python-hpa   Deployment/python-backend   cpu: 15%/50%  2         5         4          6m2s

python-hpa   Deployment/python-backend   cpu: 20%/50%  2         5         2          8m3s

```



\#### D. Fault Tolerance (Pod Deletion Recovery) \& Rolling Updates



```text

\# Pod deletion recovery

$ kubectl delete pod python-backend-f4484589b-llgcb nginx-frontend-568c95d84-sd6sj -n ecc6sn

pod "python-backend-f4484589b-llgcb" deleted

pod "nginx-frontend-568c95d84-sd6sj" deleted



$ kubectl get pods -n ecc6sn

NAME                                     READY   STATUS    RESTARTS   AGE

nginx-frontend-568c95d84-jkkwq           1/1     Running   0          43s

python-backend-f4484589b-lsdh4           1/1     Running   0          44s

python-backend-f4484589b-ntxq8           1/1     Running   0          3m24s

python-backend-f4484589b-pmt65           1/1     Running   0          3m9s

python-backend-f4484589b-t5mwv           1/1     Running   0          3m24s

python-backend-f4484589b-wjw4t           1/1     Running   0          54m

python-load-generator-564dfcb857-b29b8   1/1     Running   0          99s



\# Nginx ConfigMap HTML update

$ curl -s \[http://10.254.0.88:31234/](http://10.254.0.88:31234/) | grep "<h1>"

&#x20;   <h1>Kubernetes Homework - Two-Tier Web Application (v2 - ConfigMap Updated)</h1>



\# Python v2.0 rolling update

$ kubectl rollout status deployment/python-backend -n ecc6sn

deployment "python-backend" successfully rolled out



$ curl -s \[http://10.254.0.88:31234/api/message](http://10.254.0.88:31234/api/message)

{"application":"Kubernetes homework","message":"Hello from Python v2.0!"}



$ curl -s \[http://10.254.0.88:31234/api/info](http://10.254.0.88:31234/api/info)

{"hostname":"python-backend-666d995f96-vwwq6","version":"2.0"}

```



\#### E. Helm Validation, Installation, Upgrade, and Uninstall



```text

$ helm lint ./helm/webapp

==> Linting ./helm/webapp

\[INFO] Chart.yaml: icon is recommended



1 chart(s) linted, 0 chart(s) failed



\# Upgrade after modifying requestInterval: 1 -> 10 in values.yaml

$ ./deploy.sh

A 'webapp' release már létezik -> frissítés (upgrade)...

Release "webapp" has been upgraded. Happy Helming!

NAME: webapp

LAST DEPLOYED: Sat Dec 12 13:03:24 2026

NAMESPACE: ecc6sn

STATUS: deployed

REVISION: 3



$ kubectl logs -n ecc6sn -l app=python-load-generator --tail=3

\[LoadGenerator] Batch kész (5.03s), várakozás: 10.0s...

\[LoadGenerator] OK | host=python-backend-f4484589b-np7g5 | time=5.0s | result=67303

\[LoadGenerator] Batch kész (5.04s), várakozás: 10.0s...



\# Uninstall \& clean reinstall

$ helm uninstall webapp -n ecc6sn

release "webapp" uninstalled



$ ./deploy.sh

A 'webapp' release még nem létezik -> telepítés (install)...

Release "webapp" does not exist. Installing it now.

NAME: webapp

LAST DEPLOYED: Sat Dec 12 13:05:16 2026

NAMESPACE: ecc6sn

STATUS: deployed

REVISION: 1

```



