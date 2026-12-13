variable "hcloud_token" {
  type      = string
  sensitive = true
}
variable "admin_ssh_public_key" { type = string }
variable "admin_cidr" {
  type        = string
  description = "Address allowed to SSH, e.g. 203.0.113.10/32"
}
variable "api_allowed_cidrs" {
  type        = list(string)
  description = "Who may call the API over HTTPS (office IPs, CRM). The API also needs a key."
}
variable "api_domain" { type = string }
variable "server_type" {
  type    = string
  default = "cx22"
}
variable "location" {
  type    = string
  default = "nbg1"
}
