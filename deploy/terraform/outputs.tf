output "server_ipv4" { value = hcloud_server.leadlist.ipv4_address }
output "api_url" { value = "https://${var.api_domain}" }
