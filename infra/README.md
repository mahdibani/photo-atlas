# Infrastructure

One server on Azure, described as code:

1. **OpenTofu** (`tofu/`) creates the server, its network, its firewall and its public name.
2. **Ansible** (`ansible/`) installs the security updates and Kubernetes (k3s) on it, then deploys the application (`../k8s/`).

## Design

- **Firewall.** Only ports 80 and 443 are open to everyone. SSH is open to one address. The Kubernetes API is closed: use it through SSH.
- **No password.** The server accepts only an SSH key.
- **Cost.** The server stops itself 4 hours after it starts, and at 23:00 Paris time at the latest (`stop_after` and `stop_at` in the playbook). Its Azure identity may do only this. It does not start again by itself.
- **State.** OpenTofu writes what it created in `tofu/terraform.tfstate`. This file is on one computer and is never committed. Keep it: without it, OpenTofu does not know the server any more.

## Create the server

You need the Azure CLI, OpenTofu, and an SSH key named `photo-atlas`. In PowerShell:

```powershell
ssh-keygen -t ed25519 -f "$HOME\.ssh\photo-atlas"
az login
$env:ARM_SUBSCRIPTION_ID = az account show --query id -o tsv

cd infra/tofu
Copy-Item terraform.tfvars.example terraform.tfvars   # then write your public address in it
tofu init
tofu plan -out tfplan    # read what will be created
tofu apply tfplan
```

## Install Kubernetes

Ansible does not run on Windows: use Linux or WSL, from the root of the repository. `DOMAIN` is the name printed by `tofu output domain`.

```bash
ansible-playbook -i "DOMAIN," --private-key ~/.ssh/photo-atlas infra/ansible/playbook.yml
```

## Deploy the application

The images must be public on the GitHub container registry, and the version must be published by the CI.

```bash
ansible-playbook -i "DOMAIN," --private-key ~/.ssh/photo-atlas infra/ansible/deploy.yml
```

This deploys the last commit of `origin/main`. Add `-e version=COMMIT` to choose another one, for example to go back.

The first time, it creates random passwords for the databases and Keycloak. They exist only on the server, in Kubernetes secrets. Caddy gets the HTTPS certificate by itself.

## Manage the accounts

The administration console of Keycloak is not public. Use its command line on the server:

```bash
sudo keycloak-admin get users --fields id,username
sudo keycloak-admin delete users/ID
sudo keycloak-admin update realms/photo-atlas -s registrationAllowed=false   # no new accounts
```

## Stop, start, delete

```powershell
az vm deallocate -g photo-atlas -n photo-atlas   # stops paying for the server, not for its disk and address
az vm start -g photo-atlas -n photo-atlas
tofu destroy                                      # deletes everything, the photos too
```

If your public address changes, SSH stops working: update `terraform.tfvars`, then run `tofu apply` again.
