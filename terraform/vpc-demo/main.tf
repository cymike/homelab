# VPC + one demo workload, as code only.
#
# What this builds (if it were ever applied — it is NOT applied here):
#   one VPC, two public + two private subnets across two AZs, an internet
#   gateway, public/private route tables, one security group, and one
#   t3.micro demo instance serving a static page on port 80.
#
# What it deliberately does NOT build:
#   - No NAT gateway by default (see var.enable_nat_gateway — it costs
#     money even when idle, and the demo does not need outbound internet
#     from the private subnets).
#   - No database, load balancer, or extra instances. One workload is
#     enough to show the pattern; more would only add cost and noise.

data "aws_availability_zones" "available" {
  state = "available"
}

locals {
  # First two AZs in the region, e.g. us-west-1a and us-west-1b.
  azs = slice(data.aws_availability_zones.available.names, 0, var.az_count)

  # /24 subnets carved out of the /16 VPC: public 10.20.0.0/24 + 10.20.1.0/24,
  # private 10.20.16.0/24 + 10.20.17.0/24. The gap leaves room to grow.
  public_cidrs  = [for i in range(var.az_count) : cidrsubnet(var.vpc_cidr, 8, i)]
  private_cidrs = [for i in range(var.az_count) : cidrsubnet(var.vpc_cidr, 8, i + 16)]

  common_tags = {
    Project = var.project_name
  }
}

# --- VPC ------------------------------------------------------------------

resource "aws_vpc" "main" {
  cidr_block           = var.vpc_cidr
  enable_dns_hostnames = true
  enable_dns_support   = true

  tags = merge(local.common_tags, {
    Name = "${var.project_name}-vpc"
  })
}

resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id

  tags = merge(local.common_tags, {
    Name = "${var.project_name}-igw"
  })
}

# --- Subnets ---------------------------------------------------------------

resource "aws_subnet" "public" {
  count = var.az_count

  vpc_id                  = aws_vpc.main.id
  cidr_block              = local.public_cidrs[count.index]
  availability_zone       = local.azs[count.index]
  map_public_ip_on_launch = true

  tags = merge(local.common_tags, {
    Name = "${var.project_name}-public-${local.azs[count.index]}"
    Tier = "public"
  })
}

resource "aws_subnet" "private" {
  count = var.az_count

  vpc_id            = aws_vpc.main.id
  cidr_block        = local.private_cidrs[count.index]
  availability_zone = local.azs[count.index]

  tags = merge(local.common_tags, {
    Name = "${var.project_name}-private-${local.azs[count.index]}"
    Tier = "private"
  })
}

# --- Routing ---------------------------------------------------------------
# Public subnets route 0.0.0.0/0 to the internet gateway. Private subnets
# have only the local route — no NAT by default, so nothing in them can
# reach (or be reached from) the internet. Flip var.enable_nat_gateway
# to add a NAT gateway + route; that is a deliberate, costed decision.

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main.id
  }

  tags = merge(local.common_tags, {
    Name = "${var.project_name}-public-rt"
  })
}

resource "aws_route_table_association" "public" {
  count = var.az_count

  subnet_id      = aws_subnet.public[count.index].id
  route_table_id = aws_route_table.public.id
}

resource "aws_route_table" "private" {
  vpc_id = aws_vpc.main.id

  tags = merge(local.common_tags, {
    Name = "${var.project_name}-private-rt"
  })
}

resource "aws_route_table_association" "private" {
  count = var.az_count

  subnet_id      = aws_subnet.private[count.index].id
  route_table_id = aws_route_table.private.id
}

# NAT gateway, only when explicitly enabled (costs ~$32/month idle).
resource "aws_eip" "nat" {
  count  = var.enable_nat_gateway ? 1 : 0
  domain = "vpc"

  tags = merge(local.common_tags, {
    Name = "${var.project_name}-nat-eip"
  })
}

resource "aws_nat_gateway" "main" {
  count = var.enable_nat_gateway ? 1 : 0

  allocation_id = aws_eip.nat[0].id
  subnet_id     = aws_subnet.public[0].id

  tags = merge(local.common_tags, {
    Name = "${var.project_name}-nat"
  })

  depends_on = [aws_internet_gateway.main]
}

resource "aws_route" "private_nat" {
  count = var.enable_nat_gateway ? 1 : 0

  route_table_id         = aws_route_table.private.id
  destination_cidr_block = "0.0.0.0/0"
  nat_gateway_id         = aws_nat_gateway.main[0].id
}

# --- Demo workload ---------------------------------------------------------
# One small instance in a public subnet. HTTP (80) is open to the world
# because it serves a demo page; SSH (22) is open only to var.admin_cidr.
# No key pair is created here — bring your own (aws_key_pair) or use
# SSM Session Manager instead of SSH.

data "aws_ami" "amazon_linux" {
  most_recent = true
  owners      = ["amazon"]

  filter {
    name   = "name"
    values = ["al2023-ami-*-x86_64"]
  }
}

resource "aws_security_group" "demo" {
  name        = "${var.project_name}-demo-sg"
  description = "Demo workload: HTTP to the world, SSH only to the admin IP."
  vpc_id      = aws_vpc.main.id

  ingress {
    description = "Demo web page"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "SSH, admin IP only"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.admin_cidr]
  }

  egress {
    description = "All outbound (package installs on first boot)"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = merge(local.common_tags, {
    Name = "${var.project_name}-demo-sg"
  })
}

resource "aws_instance" "demo" {
  ami                    = data.aws_ami.amazon_linux.id
  instance_type          = var.demo_instance_type
  subnet_id              = aws_subnet.public[0].id
  vpc_security_group_ids = [aws_security_group.demo.id]

  # No key_name: SSH is not the way in by default. Add one, or use SSM,
  # only if a real apply is ever decided on.

  user_data = <<-EOF
    #!/bin/bash
    dnf install -y httpd
    systemctl enable --now httpd
    echo "<h1>${var.project_name} demo</h1><p>Served from a Terraform-managed VPC.</p>" > /var/www/html/index.html
  EOF

  tags = merge(local.common_tags, {
    Name = "${var.project_name}-demo"
  })
}
