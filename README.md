# Kubert Graph Agent

## Python Environment

Use pyenv to create new venv

```bash
pyenv install 3.12.5
pyenv virtualenv 3.12.5 agent
```

Activate the new venv

```bash
pyenv activate agent
```

Set the pyenv version as local for this directory

```bash
pyenv local agent
```

## Install Poetry

```bash
python -m pip install poetry
poetry install
```

## Kube Context

Setup the kubectl context for the project.

Check the context configuration

```bash
# List of context
kubectl config current-context
# Namespace for the current context
kubectl config view --minify -o jsonpath='{..namespace}'
```

Set the context with the new namespace

```bash
kubectl config use-context <context>
kubectl config set-context <context> --namespace=<namespace>
```

Create the new namespace for your dev

```bash
kubectl create namespace kubert-agent-patryk
```

## GCP Docker Registry

Authenticate the registry used by the images.

```bash
gcloud auth configure-docker \
    northamerica-northeast2-docker.pkg.dev
```

## DevSpace

We are adding global parameters to each command to make sure we are using the correct kube cluster and namespace.

For Dev

```bash
devspace dev --kube-context=<context> --namespace=<namespace>
```

