# One small VM runs api + worker with docker compose behind Caddy (TLS). About 5 EUR a month.
terraform {
  required_version = ">= 1.8"
  required_providers {
    hcloud = {
      source  = "hetznercloud/hcloud"
      version = "~> 1.52"
    }
  }
}

provider "hcloud" {
  token = var.hcloud_token
}

resource "hcloud_ssh_key" "admin" {
  name       = "leadlist-admin"
  public_key = var.admin_ssh_public_key
}

resource "hcloud_firewall" "leadlist" {
  name = "leadlist"
  rule {
    direction  = "in"
    protocol   = "tcp"
    port       = "443"
    source_ips = var.api_allowed_cidrs
  }
  rule {
    direction  = "in"
    protocol   = "tcp"
    port       = "80"
    source_ips = ["0.0.0.0/0", "::/0"]
  }
  rule {
    direction  = "in"
    protocol   = "tcp"
    port       = "22"
    source_ips = [var.admin_cidr]
  }
}

resource "hcloud_server" "leadlist" {
  name         = "leadlist"
  server_type  = var.server_type
  image        = "ubuntu-24.04"
  location     = var.location
  ssh_keys     = [hcloud_ssh_key.admin.id]
  firewall_ids = [hcloud_firewall.leadlist.id]
  backups      = true
  user_data    = templatefile("${path.module}/cloud-init.yaml", { api_domain = var.api_domain })
  labels       = { app = "leadlist" }
}
