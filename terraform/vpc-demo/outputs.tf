# Outputs — the identifiers an interviewer (or a next module) would ask for.

output "vpc_id" {
  description = "ID of the demo VPC."
  value       = aws_vpc.main.id
}

output "vpc_cidr" {
  description = "CIDR block of the demo VPC."
  value       = aws_vpc.main.cidr_block
}

output "public_subnet_ids" {
  description = "IDs of the public subnets (one per AZ)."
  value       = aws_subnet.public[*].id
}

output "private_subnet_ids" {
  description = "IDs of the private subnets (one per AZ)."
  value       = aws_subnet.private[*].id
}

output "demo_instance_id" {
  description = "ID of the demo workload instance."
  value       = aws_instance.demo.id
}

output "demo_public_ip" {
  description = "Public IP of the demo workload (only meaningful if applied)."
  value       = aws_instance.demo.public_ip
}

output "demo_url" {
  description = "URL of the demo page (only meaningful if applied)."
  value       = "http://${aws_instance.demo.public_dns}"
}
