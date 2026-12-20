#!/bin/sh
# Container entrypoint: rewrite the host kubeconfig so clusters are reachable
# from inside the container, then start the API server.
#
# Rewrite rules for servers bound to 127.0.0.1/localhost:
#   kind-* clusters -> https://<name>-control-plane:6443  (kind docker network)
#   anything else   -> https://host.docker.internal:<port> + tls-server-name:
#                      localhost (local certs typically SAN localhost)
# kubectl config set-cluster merges: only the given fields change.
set -e

HOST_CONFIG=/kube/host-config

if [ -f "$HOST_CONFIG" ]; then
  cp "$HOST_CONFIG" /tmp/kubeconfig
  export KUBECONFIG=/tmp/kubeconfig

  clusters=$(kubectl config view -o jsonpath='{range .clusters[*]}{.name}{"\n"}{end}' 2>/dev/null || true)
  for cluster in $clusters; do
    server=$(kubectl config view -o jsonpath="{.clusters[?(@.name==\"${cluster}\")].cluster.server}" 2>/dev/null || true)
    case "$server" in
      https://127.0.0.1:*|https://localhost:*)
        port=${server##*:}
        if [ "${cluster#kind-}" != "$cluster" ]; then
          name=${cluster#kind-}
          kubectl config set-cluster "$cluster" --server="https://${name}-control-plane:6443" >/dev/null 2>&1 \
            && echo "kubeconfig: $cluster -> ${name}-control-plane:6443"
        else
          kubectl config set-cluster "$cluster" --server="https://host.docker.internal:${port}" --tls-server-name=localhost >/dev/null 2>&1 \
            && echo "kubeconfig: $cluster -> host.docker.internal:${port} (tls-server-name=localhost)"
        fi
        ;;
    esac
  done
else
  echo "no host kubeconfig mounted; kubectl will use KUBECONFIG_PATH if set"
fi

exec uv run --no-sync uvicorn app.main:app --host 0.0.0.0 --port 8000
