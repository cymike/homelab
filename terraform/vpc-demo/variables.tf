# Inputs. Every value has a safe default except admin_cidr — SSH access
# must be an explicit choice (your IP as a /32), never a wide-open default.

variable "project_name" {
  description = "Name prefix for every resource, and the default tag."
  type        = string
  default     = "homelab-vpc-demo"
}

variable "aws_region" {
  description = "AWS region for the demo VPC. us-west-1 is Northern California."
  type        = string
  default     = "us-west-1"
}

variable "vpc_cidr" {
  description = "CIDR block for the VPC. Kept clear of the homelab's 10.0.0.0/24 and 10.11.0.0/16 ranges."
  type        = string
  default     = "10.20.0.0/16"
}

variable "az_count" {
  description = "How many Availability Zones to spread the subnets across (1-3)."
  type        = number
  default     = 2

  validation {
    condition     = var.az_count >= 1 && var.az_count <= 3
    error_message = "az_count must be between 1 and 3."
  }
}

variable "demo_instance_type" {
  description = "Instance type for the single demo workload. t3.micro is the smallest general-purpose size."
  type        = string
  default     = "t3.micro"
}

variable "admin_cidr" {
  description = "Your public IP as a /32 (e.g. 203.0.113.10/32). The only source allowed SSH to the demo instance. No default on purpose."
  type        = string

  validation {
    condition     = can(cidrhost(var.admin_cidr, 0))
    error_message = "admin_cidr must be a valid CIDR block, e.g. 203.0.113.10/32."
  }
}

variable "enable_nat_gateway" {
  description = "Create a NAT gateway so private subnets can reach the internet. OFF by default: a NAT gateway costs ~$32/month even idle, and the demo workload does not need it."
  type        = bool
  default     = false
}
