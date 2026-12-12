# ecc6snHW Helm Chart

Helm chart for deploying the Two-Tier Web Application (Nginx frontend, Python backend, HPA, and Python load generator).

## Usage

```bash
helm upgrade --install webapp ./helm/webapp --namespace ecc6sn --create-namespace

