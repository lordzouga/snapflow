import boto3
import os
import time
import json
from botocore.exceptions import ClientError
from types_boto3_ec2 import EC2Client
from types_boto3_iam import IAMClient
from types_boto3_s3 import S3Client
from types_boto3_marketplace_catalog import MarketplaceCatalogClient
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


def create_ec2_instance(ec2_client: EC2Client, ami_id, instance_type, key_name, security_group_id, subnet_id):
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
                            'Value': 'reup-clone'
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
    existing = ec2_client.describe_security_groups(
        Filters=[
            {'Name': 'group-name', 'Values': [group_name]},
            {'Name': 'vpc-id', 'Values': [vpc_id]}
        ]
    )

    if existing['SecurityGroups']:
        security_group_id = existing['SecurityGroups'][0]['GroupId']
    else:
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
    except ClientError as e:
        print(f'Error uploading file: {e}')
        return False
    return True


def main():
    ec2: EC2Client = get_ec2_client('eu-north-1')
    # Get existing instance details
    # response = ec2.describe_instances(MaxResults=5)
    key_name = "snapflow_key"

    # Get the latest RHEL 9 AMI
    latest_ami_id = get_latest_rhel9_ami(ec2)
    if latest_ami_id:
        print(f"Latest RHEL 9 AMI ID: {latest_ami_id}")
    else:
        print("Failed to get the latest RHEL 9 AMI ID.")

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
        subnet_id
    )

    if new_instance_id:
        print(f"Successfully created new instance: {new_instance_id}")
        print("To connect using SSH (once instance is fully initialized):")
        print(f"ssh -i {key_name}.pem ec2-user@<public-ip>")


def prepare_marketplace_submission(marketplace_client, ami_id):
    """
    Programmatically prepare marketplace submission using correct APIs
    """
    try:
        # Start registration via marketplace catalog API
        response = marketplace_client.start_change_set(
            Catalog='AWSMarketplace',
            ChangeSet=[
                {
                    'ChangeType': 'AddDeliveryOptions',
                    'Entity': {'Type': 'SaaSProduct@1.0'},
                    'Details': json.dumps({
                        'DeliveryOptions': [{
                            'Details': {
                                'Amis': [
                                    {
                                        'Id': ami_id,
                                        'Region': 'eu-north-1',
                                        'AccessRoleArn': 'arn:aws:iam::YOUR_ACCOUNT:role/AMIMarketplaceRole'
                                    }
                                ]
                            }
                        }]
                    })
                }
            ]
        )
        return response
    except Exception as e:
        print(f"Marketplace submission error: {e}")
        return None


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
    session = get_session()
    return session.client('marketplace-catalog')


def get_iam_client() -> IAMClient:
    """
    Create and return a boto3 IAM client.
    """
    session = get_session()
    return session.client('iam')


if __name__ == "__main__":
    # To create the role, uncomment the following lines:
    # iam_client = get_iam_client()
    # create_marketplace_ami_role(iam_client)

    s3_client = get_s3_client()
    bucket_name = 'zolalogodbucket'
    if create_s3_bucket(s3_client, bucket_name):
        upload_file_to_s3(s3_client, 'testimage.jpeg', bucket_name)

    # To run the main EC2 instance creation logic:
    # main()

    # To create an AMI from an existing instance:
    # ec2_client = get_ec2_client('eu-north-1')
    # create_ami_from_instance(ec2_client, 'i-0b5ff31a8ec105430', 'reupami')
    pass
