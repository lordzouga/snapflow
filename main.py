import boto3
import os
import time
import json
import paramiko
from botocore.exceptions import ClientError
from typing import List, Dict, Any, Optional

# Boto3 stubs for type hinting
# You would typically install these with:
# pip install boto3-stubs[ec2,iam,s3,marketplace-catalog]
from types_boto3_ec2 import EC2Client
from types_boto3_iam import IAMClient
from types_boto3_s3 import S3Client
from types_boto3_marketplace_catalog import MarketplaceCatalogClient

# Assumes a local.py file with credentials for demonstration
# In a real application, use IAM roles or other secure methods.
import local


def create_key_pair(ec2_client: EC2Client, key_name: str):
    """
    Create a new key pair and save the private key to a file.
    Returns True if successful, False otherwise.
    """
    try:
        # Check if key pair already exists
        existing_keys = ec2_client.describe_key_pairs()
        for key in existing_keys['KeyPairs']:
            if key['KeyName'] == key_name:
                print(f"Key pair '{key_name}' already exists.")
                return True

        # Create new key pair
        response = ec2_client.create_key_pair(KeyName=key_name)

        # Save private key to file
        private_key = response['KeyMaterial']
        key_file_path = f"{key_name}.pem"
        with open(key_file_path, 'w') as key_file:
            key_file.write(private_key)

        # Set correct permissions for key file (required by SSH)
        os.chmod(key_file_path, 0o400)  # Read-only by owner

        print(
            f"Created new key pair '{key_name}' and saved to {key_file_path}")
        return True
    except Exception as e:
        print(f"Error creating key pair: {e}")
        return False


def create_ec2_instance(ec2_client: EC2Client, ami_id, instance_type, key_name, security_group_id, subnet_id, instance_name: str):
    """
    Create a new EC2 instance with the specified parameters.
    """
    try:
        response = ec2_client.run_instances(
            ImageId=ami_id,
            InstanceType=instance_type,
            KeyName=key_name,
            SecurityGroupIds=[security_group_id],
            SubnetId=subnet_id,
            MinCount=1,
            MaxCount=1,
            TagSpecifications=[
                {
                    'ResourceType': 'instance',
                    'Tags': [
                        {
                            'Key': 'Name',
                            'Value': instance_name
                        }
                    ]
                }
            ]
        )

        instance_id = response['Instances'][0]['InstanceId']
        print(f"Created new instance with ID: {instance_id}")

        # Wait for instance to be running
        print("Waiting for instance to enter 'running' state...")
        waiter = ec2_client.get_waiter('instance_running')
        waiter.wait(InstanceIds=[instance_id])

        # Get instance details
        instance_info = ec2_client.describe_instances(
            InstanceIds=[instance_id])
        instance = instance_info['Reservations'][0]['Instances'][0]

        print("Instance is now running")
        print(f"Private IP: {instance.get('PrivateIpAddress', 'N/A')}")
        print(f"Public IP: {instance.get('PublicIpAddress', 'N/A')}")
        print(f"Public DNS: {instance.get('PublicDnsName', 'N/A')}")

        return instance_id
    except Exception as e:
        print(f"Error creating EC2 instance: {e}")
        return None


def get_session(region_name: str = local.region_name) -> boto3.Session:
    """
    Create and return a boto3 Session.
    If region_name is not provided, use the default region from the session.
    """
    return boto3.Session(
        aws_access_key_id=local.aws_access_key_id,
        aws_secret_access_key=local.aws_secret_access_key,
        region_name=region_name
    )


def get_latest_rhel9_ami(ec2_client: EC2Client, region: str = None):
    """
    Get the latest RHEL 9 AMI ID for the specified region.
    Red Hat AMIs are owned by account ID 309956199498.
    """
    try:
        # If region is specified, create a new client for that region
        if region and region != ec2_client.meta.region_name:
            session = get_session(region)
            ec2_client = session.client('ec2')

        # Red Hat's AWS account ID
        owner_id = '309956199498'

        # Get all RHEL 9 AMIs
        response = ec2_client.describe_images(
            Owners=[owner_id],
            Filters=[
                {
                    'Name': 'name',
                    'Values': ['RHEL-9*']
                },
                {
                    'Name': 'state',
                    'Values': ['available']
                },
                {
                    'Name': 'architecture',
                    'Values': ['x86_64']
                },
                {
                    'Name': 'free-tier-eligible',
                    'Values': ['true']
                },
                {
                    'Name': 'root-device-type',
                    'Values': ['ebs']
                },
                {
                    'Name': 'ena-support',
                    'Values': ['true']
                }
            ]
        )

        def parse_version(ami_name):
            # Extract version from names like RHEL-9.0.0_HVM-...
            import re
            match = re.search(r'RHEL-(\d+\.\d+\.\d+)', ami_name)
            if match:
                return tuple(map(int, match.group(1).split('.')))
            return (0, 0, 0)  # fallback for unexpected formats

        # Sort by version (descending) then creation date (descending)
        from datetime import datetime

        amis = sorted(response['Images'],
                      key=lambda x: (
                          -sum(parse_version(x.get('Name', ''))),
                          -datetime.fromisoformat(
                              x.get(
                                  'CreationDate', '1970-01-01T00:00:00.000Z').replace('Z', '+00:00')
                          ).timestamp()
        ))

        if not amis:
            print(
                f"No RHEL 9 AMIs found in region {ec2_client.meta.region_name}")
            return None

        # Get the newest AMI
        latest_ami = amis[0]
        print(f"Latest RHEL 9 AMI: {latest_ami['Name']}")
        print(f"AMI ID: {latest_ami['ImageId']}")
        print(f"Creation Date: {latest_ami['CreationDate']}")

        return latest_ami['ImageId']
    except Exception as e:
        print(f"Error getting latest RHEL 9 AMI: {e}")
        return None


def get_vpc_resources(ec2_client: EC2Client, group_name='snapflow-sg'):
    # Get default VPC
    vpcs = ec2_client.describe_vpcs(
        Filters=[{'Name': 'is-default', 'Values': ['true']}])
    vpc_id = vpcs['Vpcs'][0]['VpcId']

    # Check for existing security group
    try:
        existing = ec2_client.describe_security_groups(
            Filters=[
                {'Name': 'group-name', 'Values': [group_name]},
                {'Name': 'vpc-id', 'Values': [vpc_id]}
            ]
        )
        if existing['SecurityGroups']:
            security_group_id = existing['SecurityGroups'][0]['GroupId']
        else:
            raise ClientError(
                {'Error': {'Code': 'InvalidGroup.NotFound'}}, 'DescribeSecurityGroups')
    except ClientError as e:
        if e.response['Error']['Code'] == 'InvalidGroup.NotFound':
            # Create security group if not found
            sg = ec2_client.create_security_group(
                GroupName=group_name,
                Description='snapflow security group',
                VpcId=vpc_id
            )
            security_group_id = sg['GroupId']

            # Add multiple ingress rules in one call
            ec2_client.authorize_security_group_ingress(
                GroupId=security_group_id,
                IpPermissions=[
                    {
                        'IpProtocol': 'tcp',
                        'FromPort': 22,
                        'ToPort': 22,
                        'IpRanges': [{'CidrIp': '0.0.0.0/0'}]
                    },
                    {
                        'IpProtocol': 'tcp',
                        'FromPort': 80,
                        'ToPort': 80,
                        'IpRanges': [{'CidrIp': '0.0.0.0/0'}]
                    },
                    {
                        'IpProtocol': 'tcp',
                        'FromPort': 443,
                        'ToPort': 443,
                        'IpRanges': [{'CidrIp': '0.0.0.0/0'}]
                    }
                ]
            )
        else:
            raise

    # Get first subnet in availability zone
    subnets = ec2_client.describe_subnets(
        Filters=[{'Name': 'vpc-id', 'Values': [vpc_id]}])
    subnet_id = subnets['Subnets'][0]['SubnetId']

    return security_group_id, subnet_id


def get_ec2_client(region_name: str) -> EC2Client:
    """
    Create and return a boto3 EC2 client.
    If region_name is not provided, use the default region from the session.
    """
    session = get_session(region_name)
    return session.client('ec2', region_name=region_name)


def create_ami_from_instance(ec2_client: EC2Client, instance_id: str, ami_name: str) -> str:
    """
    Create AMI from a running EC2 instance
    Args:
        ec2_client: boto3 EC2 client
        instance_id: ID of instance to image
        ami_name: Name for the new AMI
    Returns:
        ami_id: ID of the created AMI
    """
    try:
        response = ec2_client.create_image(
            InstanceId=instance_id,
            Name=ami_name,
            Description=f"AMI created from instance {instance_id}",
            NoReboot=False  # Set to False for more consistent state
        )
        ami_id = response['ImageId']

        # Wait for AMI to be available
        waiter = ec2_client.get_waiter('image_available')
        waiter.wait(ImageIds=[ami_id])

        print(f"Created AMI {ami_id} from instance {instance_id}")
        return ami_id
    except Exception as e:
        print(f"Error creating AMI: {e}")
        raise


def remove_default_ssh_keys(instance_ip: str, key_path: str, username: str = "ec2-user") -> bool:
    """
    Connect to EC2 instance via SSH and remove default SSH keys to prevent default access.

    Args:
        instance_ip: Public IP address of the EC2 instance
        key_path: Path to the private key file (.pem)
        username: SSH username (default: ec2-user)

    Returns:
        bool: True if successful, False otherwise
    """
    try:
        print(f"Connecting to {instance_ip} to remove default SSH keys...")

        # Create SSH client
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        # Load private key
        key = paramiko.RSAKey.from_private_key_file(key_path)

        # Connect to instance
        ssh.connect(hostname=instance_ip, username=username, pkey=key)

        # Commands to remove default SSH keys for common users
        commands = [
            # Remove authorized_keys for ec2-user
            "sudo rm -f /home/ec2-user/.ssh/authorized_keys",
            "sudo rm -f /home/ec2-user/.ssh/authorized_keys2",

            # Remove authorized_keys for root
            "sudo rm -f /root/.ssh/authorized_keys",
            "sudo rm -f /root/.ssh/authorized_keys2",

            # Remove authorized_keys for other common default users
            "sudo rm -f /home/admin/.ssh/authorized_keys",
            "sudo rm -f /home/admin/.ssh/authorized_keys2",
            "sudo rm -f /home/ubuntu/.ssh/authorized_keys",
            "sudo rm -f /home/ubuntu/.ssh/authorized_keys2",

            # Remove any host SSH keys (optional, for additional security)
            "sudo rm -f /etc/ssh/ssh_host_*",

            # Regenerate host keys (recommended after removal)
            "sudo ssh-keygen -A",

            # Restart SSH service to apply changes
            "sudo systemctl restart sshd"
        ]

        for command in commands:
            stdin, stdout, stderr = ssh.exec_command(command)
            exit_status = stdout.channel.recv_exit_status()
            if exit_status == 0:
                print(f"Successfully executed: {command}")
            else:
                error = stderr.read().decode().strip()
                if error and "No such file or directory" not in error:
                    print(f"Warning executing '{command}': {error}")

        ssh.close()
        print("Successfully removed default SSH keys from the instance")
        return True

    except Exception as e:
        print(f"Error removing default SSH keys: {e}")
        return False


def get_s3_client() -> S3Client:
    """
    Create and return an S3 client
    Uses the session credentials from get_session().
    """
    session = get_session()
    return session.client('s3')


def create_s3_bucket(s3_client: S3Client, bucket_name: str) -> bool:
    """Create an S3 bucket using provided client

    Args:
        s3_client: Initialized boto3 S3 client
        bucket_name: Name for the new bucket

    Returns:
        bool: True if created successfully, False otherwise
    """
    try:
        # Get region from client
        region = s3_client.meta.region_name

        # us-east-1 is special case that doesn't need LocationConstraint
        if region == 'us-east-1':
            s3_client.create_bucket(Bucket=bucket_name)
        else:
            s3_client.create_bucket(
                Bucket=bucket_name,
                CreateBucketConfiguration={'LocationConstraint': region}
            )

        # Remove blocking public access to allow public read access
        s3_client.put_public_access_block(
            Bucket=bucket_name,
            PublicAccessBlockConfiguration={
                'BlockPublicAcls': False,
                'IgnorePublicAcls': False,
                'BlockPublicPolicy': False,
                'RestrictPublicBuckets': False
            }
        )

        # Set Object Ownership to allow ACLs
        s3_client.put_bucket_ownership_controls(
            Bucket=bucket_name,
            OwnershipControls={
                'Rules': [
                    {
                        'ObjectOwnership': 'ObjectWriter'
                    }
                ]
            }
        )
        print(f"Successfully created bucket: {bucket_name}")
        return True
    except ClientError as e:
        error_code = e.response['Error']['Code']
        if error_code == 'BucketAlreadyOwnedByYou':
            print(f"Bucket '{bucket_name}' already exists and you own it.")
            return True
        print(f"Error creating bucket {bucket_name}: {error_code} - {e}")
        return False
    except Exception as e:
        print(f"Unexpected error creating bucket {bucket_name}: {e}")
        return False


def upload_file_to_s3(s3_client: S3Client, file_path, bucket_name, object_name=None):
    if object_name is None:
        object_name = os.path.basename(file_path)

    # Determine content type based on file extension
    content_type = 'binary/octet-stream'  # default
    if file_path.lower().endswith('.jpeg') or file_path.lower().endswith('.jpg'):
        content_type = 'image/jpeg'
    elif file_path.lower().endswith('.png'):
        content_type = 'image/png'
    elif file_path.lower().endswith('.gif'):
        content_type = 'image/gif'

    try:
        # Upload file with content type and ACL
        s3_client.upload_file(
            file_path,
            bucket_name,
            object_name,
            ExtraArgs={
                'ContentType': content_type,
                'ACL': 'public-read'
            }
        )
        print(
            f'File {file_path} uploaded to {bucket_name} with content type {content_type}')
        print(f'File {object_name} is now publicly accessible')
        return f"s3://{bucket_name}/{object_name}"
    except ClientError as e:
        print(f'Error uploading file: {e}')
        return None
    return True


def main():
    ec2: EC2Client = get_ec2_client('eu-north-1')
    # Get existing instance details
    # response = ec2.describe_instances(MaxResults=5)
    key_name = "snapflow_key"

    # Get the latest RHEL 9 AMI
    latest_ami_id = get_latest_rhel9_ami(ec2)
    if not latest_ami_id:
        print("Failed to get the latest RHEL 9 AMI ID. Aborting.")
        return

    create_key_pair(ec2, key_name)
    security_group_id, subnet_id = get_vpc_resources(ec2)
    print(f"Security Group ID: {security_group_id}")
    print(f"Subnet ID: {subnet_id}")

    # Create new instance
    print("\nCreating new EC2 instance similar to existing one...")
    new_instance_id = create_ec2_instance(
        ec2,
        latest_ami_id,
        't3.micro',
        key_name,
        security_group_id,
        subnet_id,
        "snapflow_new",
    )

    if new_instance_id:
        print(f"Successfully created new instance: {new_instance_id}")

        # Wait for instance to be fully ready (including SSH)
        print("Waiting for instance to be fully ready for SSH...")
        time.sleep(60)  # Additional wait for SSH to be ready

        # Get instance details including public IP
        instance_details = ec2.describe_instances(
            InstanceIds=[new_instance_id])
        instance = instance_details['Reservations'][0]['Instances'][0]
        public_ip = instance.get('PublicIpAddress')

        if public_ip:
            print(f"Instance public IP: {public_ip}")

            # Remove default SSH keys to prevent default access
            key_path = f"{key_name}.pem"
            if os.path.exists(key_path):
                print("Removing default SSH keys from the instance...")
                success = remove_default_ssh_keys(public_ip, key_path)
                if success:
                    print(
                        "Default SSH keys successfully removed. Instance is now secure.")
                else:
                    print(
                        "Warning: Failed to remove default SSH keys. Manual intervention may be required.")
            else:
                print(
                    f"Warning: Private key file {key_path} not found. Cannot remove default SSH keys.")

            print("\nTo connect using SSH (after removing default keys):")
            print(f"ssh -i {key_name}.pem ec2-user@{public_ip}")
        else:
            print(
                "Warning: No public IP assigned to instance. Cannot remove default SSH keys remotely.")


def create_marketplace_ami_role(iam_client: IAMClient):
    """
    Creates the AMIMarketplaceRole IAM role and attaches the AWSMarketplaceAMIIngestion policy.
    """
    role_name = "AMIMarketplaceRole"

    # Trust policy for the AWS Marketplace
    assume_role_policy_document = json.dumps({
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {
                    "Service": "assets.marketplace.amazonaws.com"
                },
                "Action": "sts:AssumeRole"
            }
        ]
    })

    try:
        # Check if the role already exists
        try:
            iam_client.get_role(RoleName=role_name)
            print(f"IAM role '{role_name}' already exists.")
        except ClientError as e:
            if e.response['Error']['Code'] == 'NoSuchEntity':
                # Create the role if it doesn't exist
                iam_client.create_role(
                    RoleName=role_name,
                    AssumeRolePolicyDocument=assume_role_policy_document,
                    Description="Gives AWS Marketplace permission to access and validate your AMIs"
                )
                print(f"Successfully created IAM role: {role_name}")
            else:
                # Re-raise other errors
                raise

        # Attach the AWSMarketplaceAMIIngestion policy
        policy_arn = "arn:aws:iam::aws:policy/AWSMarketplaceAMIIngestion"
        iam_client.attach_role_policy(
            RoleName=role_name,
            PolicyArn=policy_arn
        )
        print(f"Successfully attached policy {policy_arn} to role {role_name}")
        return True
    except ClientError as e:
        print(f"Error creating role or attaching policy: {e}")
        return False


def get_marketplace_client() -> MarketplaceCatalogClient:
    """
    Create and return a boto3 Marketplace client.
    """
    session = get_session(region_name="us-east-1")
    return session.client('marketplace-catalog')


def get_iam_client() -> IAMClient:
    """
    Create and return a boto3 IAM client.
    """
    session = get_session()
    return session.client('iam')


def build_product_update_payload(
    product_title: str,
    short_description: str,
    long_description: str,
    product_highlights: List[str],
    logo_s3_url: str,
    support_description: str,
    categories: List[str],
    search_keywords: List[str],
    additional_resources: List[Dict[str, str]]
) -> Dict[str, Any]:
    """
    Builds the DetailsDocument for an UpdateInformation change type.

    This payload is used to populate a draft product with its required metadata
    after it has been created with the 'CreateProduct' change type.

    Args:
        product_title: The title of the product.
        short_description: A brief description of the product.
        long_description: A detailed description of the product.
        product_highlights: A list of key features or highlights.
        logo_s3_url: The public S3 URL for the logo.
        support_description: Details about the available support.
        categories: A list of relevant product categories.
        search_keywords: A list of keywords for search.
        additional_resources: A list of links to additional resources.

    Returns:
        A dictionary representing the DetailsDocument for the change set.
    """
    # This structure directly maps to the 'UpdateInformation' DetailsDocument
    # in the provided documentation.
    details_document = {
        # Correct field name is 'ProductTitle'
        "ProductTitle": product_title,
        # Correct field name is 'ShortDescription'
        "ShortDescription": short_description,
        # Correct field name is 'LongDescription'
        "LongDescription": long_description,
        # Correct field name is 'LogoUrl', which takes a direct S3 URL.
        # Creating an ImageAsset is a different, more complex workflow.
        "LogoUrl": logo_s3_url,
        # Correct field name is 'Highlights'
        "Highlights": product_highlights,
        # Correct field name is 'SupportDescription'. Support email should be included here.
        "SupportDescription": support_description,
        # Correct field name is 'Categories'
        "Categories": categories,
        # 'SearchKeywords' is a required field for the initial population of a product.
        "SearchKeywords": search_keywords,
        # 'AdditionalResources' is also required.
        "AdditionalResources": additional_resources
    }
    return details_document


def _start_and_monitor_changeset(
    marketplace_client: MarketplaceCatalogClient,
    change_set_payload: Dict[str, Any],
    change_name: str,
    dry_run: bool = False
) -> Optional[Dict[str, Any]]:
    """
    A helper function to start a change set, monitor its progress, and return the result.
    In dry_run mode, it only prints the payload.
    """
    print(f"--- Preparing Change Set: {change_name} ---")
    print(json.dumps(change_set_payload, indent=2))

    if dry_run:
        print(f"DRY RUN: Skipping actual API call for '{change_name}'.\n")
        # For dry run, we need to return a mock response if the next step depends on it.
        if change_name == "Create Draft Product":
            return {"Entity": {"Identifier": "prod-DRYRUN12345"}}
        return None

    try:
        response = marketplace_client.start_change_set(**change_set_payload)
        change_set_id = response['ChangeSetId']
        print(
            f"Successfully started change set '{change_name}' with ID: {change_set_id}")

        while True:
            desc = marketplace_client.describe_change_set(
                Catalog="AWSMarketplace", ChangeSetId=change_set_id
            )
            status = desc['Status']
            print(f"  -> Current status: {status}...")

            if status == 'SUCCEEDED':
                print(f"Change set '{change_name}' completed successfully.\n")
                return desc['ChangeSet'][0]
            elif status == 'FAILED':
                failure_desc = desc.get(
                    'FailureDescription', 'No failure description provided.')
                error_list = desc['ChangeSet'][0].get('ErrorDetailList', [])
                raise Exception(
                    f"Change set '{change_name}' failed. Reason: {failure_desc} | Errors: {error_list}")

            time.sleep(10)  # Wait before polling again

    except ClientError as e:
        print(f"An API error occurred during '{change_name}': {e}")
        raise


def step_1_create_draft_product(
    marketplace_client: MarketplaceCatalogClient, product_type: str, product_title: str, dry_run: bool = False
) -> Optional[str]:
    """
    Creates a new product in a Draft state. This is the first step.
    Returns the new product ID.
    """
    payload = {
        "Catalog": "AWSMarketplace",
        "ChangeSet": [
            {
                "ChangeType": "CreateProduct",
                "Entity": {"Type": product_type},
                "DetailsDocument": {"ProductTitle": product_title},
            }
        ],
    }
    result = _start_and_monitor_changeset(
        marketplace_client, payload, "Create Draft Product", dry_run)
    return result['Entity'].get('Identifier') if result else None


def step_2_update_product_information(
    marketplace_client: MarketplaceCatalogClient, product_id: str, product_type: str, details_doc: Dict[str, Any], dry_run: bool = False
):
    """
    Populates the Draft product with its metadata (descriptions, logo, categories, etc.).
    """
    payload = {
        "Catalog": "AWSMarketplace",
        "ChangeSet": [
            {
                "ChangeType": "UpdateInformation",
                "Entity": {"Type": product_type, "Identifier": product_id},
                "DetailsDocument": details_doc,
            }
        ],
    }
    _start_and_monitor_changeset(
        marketplace_client, payload, "Update Product Information", dry_run)


if __name__ == "__main__":
    # To create the role, uncomment the following lines:
    # iam_client = get_iam_client()
    # create_marketplace_ami_role(iam_client)

    # To run the S3 bucket creation and file upload:
    # s3_client = get_s3_client()
    # bucket_name = 'zolalogodbucket'
    # if create_s3_bucket(s3_client, bucket_name):
    #    upload_file_to_s3(s3_client, 'product_logo.png',
    #                      bucket_name, 'assets/product_logo.png')

    # To run the main EC2 instance creation logic:
    # main()

    # To create an AMI from an existing instance:
    # ec2_client = get_ec2_client('eu-north-1')
    # create_ami_from_instance(ec2_client, 'i-0af36d1e0b409eacb', 'snapflowami')

    # --- Correct Marketplace Product Creation Workflow ---

    # NOTE: In a real script, you would make these API calls and wait for each
    # change set to succeed before proceeding to the next step.
    # The 'product_id' would be retrieved from the response of the first call.

    # --- 1. Define Product Details ---
    # This data will be used across the different API calls.
    product_type = "AmiProduct@1.0"
    product_title = "Red Hat Enterprise Linux 9 - Enterprise Production AMI"
    # Placeholder for the product ID you get after the CreateProduct call succeeds.
    # For this example, we'll hardcode it.
    newly_created_product_id = "prod-12345abcdefgh"

    print("--- Payload for Step 1: CreateProduct ---")

    marketplace_client = get_marketplace_client()
    newly_created_product_id = step_1_create_draft_product(
        marketplace_client, product_type, product_title)

    print(f"Newly created product ID: {newly_created_product_id}")
    '''
    # In real code:
    # marketplace_client = get_marketplace_client()
    # response = marketplace_client.start_change_set(**create_product_payload)
    # Then, monitor the change set until it succeeds and retrieve the new Product ID.

    # --- 3. Step 2: Update Product Information (Metadata) ---
    # Once the product is created, you populate it with details using UpdateInformation.
    # This is where your original manifest's data correctly belongs.
    update_info_details = build_product_update_payload(
        product_title=product_title,
        short_description="Enterprise-grade Red Hat Enterprise Linux 9 with long-term support, security certifications, and production-ready optimizations.",
        long_description="Red Hat Enterprise Linux 9 delivers the proven stability and security that enterprise environments demand. This production-ready AMI includes the latest RHEL 9 release with 10-year lifecycle support, commercial-grade security certifications including FIPS 140-3, and comprehensive compliance frameworks. Optimized for cloud-native applications with enhanced performance tuning for modern AWS instance types, built-in subscription management, and seamless integration with Red Hat's ecosystem of certified software and tools.",
        product_highlights=[
            "Red Hat Enterprise Linux 9 with 10+ years of enterprise lifecycle support",
            "FIPS 140-3 and Common Criteria EAL4+ certified with SELinux enforcement",
            "Production-tested kernel optimizations for AWS Graviton and x86 instances",
        ],
        logo_s3_url="https://zolalogodbucket.s3.eu-north-1.amazonaws.com/assets/product_logo.png",
        support_description="Support is available 24/7 via email at support@netloop.com and Slack. Enterprise SLAs available.",
        categories=["Operating Systems",
                    "Enterprise Applications", "Security"],
        search_keywords=["RHEL", "Linux", "Red Hat", "Enterprise OS"],
        additional_resources=[
            {
                "Text": "Official RHEL Documentation",
                "Url": "https://access.redhat.com/documentation/en-us/red_hat_enterprise_linux/9"
            }
        ]
    )

    update_information_payload = {
        "Catalog": "AWSMarketplace",
        "ChangeSet": [
            {
                "ChangeType": "UpdateInformation",
                "Entity": {
                    "Type": product_type,
                    "Identifier": newly_created_product_id
                },
                "DetailsDocument": update_info_details
            }
        ]
    }
    print("\n--- Payload for Step 2: UpdateInformation ---")
    print(json.dumps(update_information_payload, indent=2))
    # In real code:
    # response = marketplace_client.start_change_set(**update_information_payload)
    # Monitor the change set for success.

    # --- 4. Step 3: Add AMI Delivery Options ---
    # The 'ProductAmiLists' from your original code is not part of CreateProduct or
    # UpdateInformation. It's added as a "Delivery Option" in a separate call.
    # This example is inferred from other parts of the documentation and common API patterns.
    # The specific change type might be AddVersion or AddDeliveryOptions.
    add_delivery_option_payload = {
        "Catalog": "AWSMarketplace",
        "ChangeSet": [
            {
                # This is the change type for adding versions/AMIs
                "ChangeType": "AddDeliveryOptions",
                "Entity": {
                    "Type": product_type,
                    "Identifier": newly_created_product_id
                },
                "DetailsDocument": {
                    "Version": {
                        "VersionTitle": "9.1.0"
                    },
                    "DeliveryOptions": [
                        {
                            "Details": {
                                "AmiDeliveryOptionDetails": {
                                    "AmiSource": {
                                        "AmiId": "ami-09e39aa85cbcc1034",
                                        "AccessRoleArn": "arn:aws:iam::393556365467:role/AMIMarketplaceRole",
                                        "UserName": "ec2-user",
                                        "OperatingSystemName": "Red Hat Enterprise Linux",
                                        "OperatingSystemVersion": "9.1"
                                    }
                                }
                            }
                        }
                    ]
                }
            }
        ]
    }
    print("\n--- Payload for Step 3: AddDeliveryOptions ---")
    print(json.dumps(add_delivery_option_payload, indent=2))

    # --- 5. Step 4: Release the Product ---
    # After all details are added and validated, you release the product.
    release_product_payload = {
        "Catalog": "AWSMarketplace",
        "ChangeSet": [
            {
                "ChangeType": "ReleaseProduct",
                "Entity": {
                    "Type": product_type,
                    "Identifier": newly_created_product_id
                },
                "DetailsDocument": {}  # This change type takes no details
            }
        ]
    }
    print("\n--- Payload for Step 4: ReleaseProduct ---")
    print(json.dumps(release_product_payload, indent=2))

    # You would then call the marketplace client with one of these payloads,
    # for example:
    # marketplace_client = get_marketplace_client()
    # response = marketplace_client.start_change_set(**create_product_payload)
    # print("Marketplace API response:", response)
    '''
