"""
Conversion service for managing Docker image to AMI conversions.
"""

import json
import uuid
import asyncio
from typing import Dict, Any, Optional, List
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.conversion import AMIConversion
from app.models.docker import DockerImage
from app.models.aws import AWSCredential
from app.schemas.conversion import (
    AMIConversionCreate,
    AMIConversionUpdate,
    BaseAMIOptions
)
from app.services.aws_service import AWSService
from app.core.exceptions import (
    ValidationError,
    NotFoundError,
    ConflictError,
    AWSError,
    ConversionError
)
from app.core.logging import get_logger, AuditLogger

logger = get_logger(__name__)


class ConversionService:
    """
    Service for managing Docker image to AMI conversions.
    """
    
    def __init__(self, db: AsyncSession):
        self.db = db
        self.aws_service = AWSService(db)
        self._running_conversions = {}  # Track running conversions
    
    async def create_conversion(
        self,
        user_id: str,
        conversion_data: AMIConversionCreate,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Create a new AMI conversion.
        
        Args:
            user_id: User ID
            conversion_data: Conversion data
            client_ip: Client IP address
            
        Returns:
            Created conversion data
            
        Raises:
            ValidationError: If validation fails
            NotFoundError: If resources not found
        """
        try:
            # Validate Docker image exists and belongs to user
            docker_image = await self._get_docker_image_by_id(
                user_id, conversion_data.docker_image_id
            )
            if not docker_image:
                raise NotFoundError("Docker image not found")
            
            # Validate AWS credential exists and belongs to user
            aws_credential = await self._get_aws_credential_by_id(
                user_id, conversion_data.aws_credential_id
            )
            if not aws_credential:
                raise NotFoundError("AWS credential not found")
            
            # Validate Docker image is compatible
            if not docker_image.is_linux_image():
                raise ValidationError("Only Linux Docker images can be converted to AMIs")
            
            if not docker_image.has_supported_architecture():
                raise ValidationError("Docker image architecture is not supported")
            
            # Create conversion
            conversion = AMIConversion(
                user_id=user_id,
                docker_image_id=conversion_data.docker_image_id,
                aws_credential_id=conversion_data.aws_credential_id,
                conversion_name=conversion_data.conversion_name,
                base_ami_id=conversion_data.base_ami_id,
                instance_type=conversion_data.instance_type,
                region=conversion_data.region,
                availability_zone=conversion_data.availability_zone,
                subnet_id=conversion_data.subnet_id,
                security_group_id=conversion_data.security_group_id,
                key_pair_name=conversion_data.key_pair_name,
                tags=conversion_data.tags,
                user_data=conversion_data.user_data,
                status="pending",
                progress_percentage=0,
                total_steps=9  # Default number of steps
            )
            
            self.db.add(conversion)
            await self.db.flush()
            await self.db.refresh(conversion)
            
            # Log the creation
            AuditLogger.log_action(
                user_id=user_id,
                action="ami_conversion_created",
                resource_type="ami_conversion",
                resource_id=str(conversion.id),
                details={
                    "conversion_name": conversion_data.conversion_name,
                    "docker_image_id": conversion_data.docker_image_id,
                    "aws_credential_id": conversion_data.aws_credential_id
                },
                client_ip=client_ip
            )
            
            # Start the conversion in the background
            asyncio.create_task(
                self._run_conversion_background(str(conversion.id))
            )
            
            return self._conversion_to_dict(conversion)
            
        except (ValidationError, NotFoundError):
            raise
        except Exception as e:
            logger.error(f"Failed to create AMI conversion: {str(e)}")
            raise ValidationError("Failed to create AMI conversion")
    
    async def get_conversions(
        self,
        user_id: str,
        page: int = 1,
        size: int = 20
    ) -> Dict[str, Any]:
        """
        Get all AMI conversions for a user.
        
        Args:
            user_id: User ID
            page: Page number
            size: Page size
            
        Returns:
            List of conversions
        """
        try:
            # Calculate offset
            offset = (page - 1) * size
            
            # Get conversions
            result = await self.db.execute(
                select(AMIConversion)
                .where(AMIConversion.user_id == user_id)
                .order_by(AMIConversion.created_at.desc())
                .offset(offset)
                .limit(size)
            )
            conversions = result.scalars().all()
            
            # Get total count
            count_result = await self.db.execute(
                select(AMIConversion).where(AMIConversion.user_id == user_id)
            )
            total = len(count_result.scalars().all())
            
            return {
                "conversions": [self._conversion_to_dict(conv) for conv in conversions],
                "total": total,
                "page": page,
                "size": size
            }
            
        except Exception as e:
            logger.error(f"Failed to get AMI conversions: {str(e)}")
            raise ValidationError("Failed to retrieve AMI conversions")
    
    async def get_conversion(
        self,
        user_id: str,
        conversion_id: str
    ) -> Dict[str, Any]:
        """
        Get a specific AMI conversion.
        
        Args:
            user_id: User ID
            conversion_id: Conversion ID
            
        Returns:
            Conversion data
            
        Raises:
            NotFoundError: If conversion not found
        """
        try:
            conversion = await self._get_conversion_by_id(conversion_id)
            if not conversion:
                raise NotFoundError("AMI conversion not found")
            
            # Convert both to string for comparison
            if str(conversion.user_id) != str(user_id):
                raise NotFoundError("AMI conversion not found")
            
            return self._conversion_to_dict(conversion)
            
        except NotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to get AMI conversion: {str(e)}")
            raise ValidationError("Failed to retrieve AMI conversion")
    
    async def update_conversion(
        self,
        user_id: str,
        conversion_id: str,
        update_data: AMIConversionUpdate,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Update an AMI conversion.
        
        Args:
            user_id: User ID
            conversion_id: Conversion ID
            update_data: Update data
            client_ip: Client IP address
            
        Returns:
            Updated conversion data
            
        Raises:
            NotFoundError: If conversion not found
            ValidationError: If conversion is running
        """
        try:
            conversion = await self._get_conversion_by_id(conversion_id)
            if not conversion or str(conversion.user_id) != str(user_id):
                raise NotFoundError("AMI conversion not found")
            
            # Cannot update running conversions
            if conversion.is_running():
                raise ValidationError("Cannot update a running conversion")
            
            # Update fields
            update_dict = update_data.model_dump(exclude_unset=True)
            for field, value in update_dict.items():
                setattr(conversion, field, value)
            
            await self.db.flush()
            await self.db.refresh(conversion)
            
            # Log the update
            AuditLogger.log_action(
                user_id=user_id,
                action="ami_conversion_updated",
                resource_type="ami_conversion",
                resource_id=conversion_id,
                details={"conversion_name": conversion.conversion_name},
                client_ip=client_ip
            )
            
            return self._conversion_to_dict(conversion)
            
        except (NotFoundError, ValidationError):
            raise
        except Exception as e:
            logger.error(f"Failed to update AMI conversion: {str(e)}")
            raise ValidationError("Failed to update AMI conversion")
    
    async def cancel_conversion(
        self,
        user_id: str,
        conversion_id: str,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Cancel an AMI conversion.
        
        Args:
            user_id: User ID
            conversion_id: Conversion ID
            client_ip: Client IP address
            
        Returns:
            Cancellation response
            
        Raises:
            NotFoundError: If conversion not found
            ValidationError: If conversion cannot be cancelled
        """
        try:
            conversion = await self._get_conversion_by_id(conversion_id)
            if not conversion or str(conversion.user_id) != str(user_id):
                raise NotFoundError("AMI conversion not found")
            
            # Check if conversion can be cancelled
            if not conversion.can_be_cancelled():
                raise ValidationError("Conversion cannot be cancelled")
            
            # Cancel the conversion
            conversion.cancel_conversion()
            await self.db.flush()
            
            # Log the cancellation
            AuditLogger.log_action(
                user_id=user_id,
                action="ami_conversion_cancelled",
                resource_type="ami_conversion",
                resource_id=conversion_id,
                details={"conversion_name": conversion.conversion_name},
                client_ip=client_ip
            )
            
            return {"message": "AMI conversion cancelled successfully"}
            
        except (NotFoundError, ValidationError):
            raise
        except Exception as e:
            logger.error(f"Failed to cancel AMI conversion: {str(e)}")
            raise ValidationError("Failed to cancel AMI conversion")
    
    async def get_base_ami_options(
        self,
        options: BaseAMIOptions
    ) -> Dict[str, Any]:
        """
        Get base AMI options for a given OS and region.
        
        Args:
            options: Base AMI options
            
        Returns:
            List of base AMI options
        """
        try:
            # This would typically query AWS for available AMIs
            # For now, return some common options
            base_amis = []
            
            if options.os_type == "linux":
                if options.os_version == "ubuntu-20.04":
                    base_amis.append({
                        "ami_id": "ami-0c55b159cbfafe1f0",
                        "name": "Ubuntu 20.04 LTS",
                        "description": "Official Ubuntu 20.04 LTS",
                        "owner": "099720109477"
                    })
                elif options.os_version == "ubuntu-22.04":
                    base_amis.append({
                        "ami_id": "ami-053b0d53c279acc90",
                        "name": "Ubuntu 22.04 LTS",
                        "description": "Official Ubuntu 22.04 LTS",
                        "owner": "099720109477"
                    })
                elif options.os_version == "amazon-linux-2":
                    base_amis.append({
                        "ami_id": "ami-0c02fb55956c7d316",
                        "name": "Amazon Linux 2",
                        "description": "Official Amazon Linux 2",
                        "owner": "137112412989"
                    })
            
            return {"base_amis": base_amis}
            
        except Exception as e:
            logger.error(f"Failed to get base AMI options: {str(e)}")
            raise ValidationError("Failed to retrieve base AMI options")
    
    async def get_instance_types(
        self,
        region: str = "us-east-1"
    ) -> Dict[str, Any]:
        """
        Get available EC2 instance types.
        
        Args:
            region: AWS region
            
        Returns:
            List of instance types
        """
        try:
            # This would typically query AWS for available instance types
            # For now, return some common options
            instance_types = [
                {
                    "name": "t3.micro",
                    "description": "General purpose instance",
                    "vcpu": 2,
                    "memory_gb": 1.0,
                    "storage": "EBS only",
                    "network_performance": "Low to Moderate",
                    "price_per_hour": 0.0104
                },
                {
                    "name": "t3.small",
                    "description": "General purpose instance",
                    "vcpu": 2,
                    "memory_gb": 2.0,
                    "storage": "EBS only",
                    "network_performance": "Low to Moderate",
                    "price_per_hour": 0.0208
                },
                {
                    "name": "t3.medium",
                    "description": "General purpose instance",
                    "vcpu": 2,
                    "memory_gb": 4.0,
                    "storage": "EBS only",
                    "network_performance": "Low to Moderate",
                    "price_per_hour": 0.0416
                },
                {
                    "name": "m5.large",
                    "description": "General purpose instance",
                    "vcpu": 2,
                    "memory_gb": 8.0,
                    "storage": "EBS only",
                    "network_performance": "Up to 10 Gbps",
                    "price_per_hour": 0.096
                }
            ]
            
            return {"instance_types": instance_types, "region": region}
            
        except Exception as e:
            logger.error(f"Failed to get instance types: {str(e)}")
            raise ValidationError("Failed to retrieve instance types")
    
    async def _run_conversion_background(self, conversion_id: str):
        """
        Run the conversion process in the background.
        
        Args:
            conversion_id: Conversion ID
        """
        try:
            # Check if conversion is already running
            if conversion_id in self._running_conversions:
                logger.warning(f"Conversion {conversion_id} is already running")
                return
            
            # Mark as running
            self._running_conversions[conversion_id] = True
            
            # Get conversion
            conversion = await self._get_conversion_by_id(conversion_id)
            if not conversion:
                logger.error(f"Conversion {conversion_id} not found")
                return
            
            # Start the conversion
            conversion.start_conversion()
            await self.db.flush()
            
            # Get Docker image and AWS credential
            docker_image = await self._get_docker_image_by_id(
                conversion.user_id, conversion.docker_image_id
            )
            aws_credential = await self._get_aws_credential_by_id(
                conversion.user_id, conversion.aws_credential_id
            )
            
            # Run the conversion steps
            await self._run_conversion_steps(conversion, docker_image, aws_credential)
            
        except Exception as e:
            logger.error(f"Background conversion failed: {str(e)}")
            
            # Mark as failed
            try:
                conversion.fail_conversion(str(e))
                await self.db.flush()
            except Exception as db_error:
                logger.error(f"Failed to update conversion status: {str(db_error)}")
        finally:
            # Clean up
            if conversion_id in self._running_conversions:
                del self._running_conversions[conversion_id]
    
    async def _run_conversion_steps(
        self,
        conversion: AMIConversion,
        docker_image: DockerImage,
        aws_credential: AWSCredential
    ):
        """
        Run the conversion steps following the main.py routine.
        
        Args:
            conversion: Conversion object
            docker_image: Docker image object
            aws_credential: AWS credential object
        """
        try:
            # Step 1: Create key pair
            conversion.update_progress(10, "Creating EC2 key pair")
            await self.db.flush()
            
            key_name = f"snapflow-key-{conversion.id[:8]}"
            key_path = await self._create_key_pair(conversion, aws_credential, key_name)
            
            # Step 2: Get VPC resources
            conversion.update_progress(20, "Getting VPC resources")
            await self.db.flush()
            
            security_group_id, subnet_id = await self._get_vpc_resources(conversion, aws_credential)
            
            # Step 3: Launch EC2 instance
            conversion.update_progress(30, "Launching EC2 instance")
            await self.db.flush()
            
            instance_id = await self._launch_ec2_instance(
                conversion, docker_image, aws_credential, key_name, security_group_id, subnet_id
            )
            conversion.instance_id = instance_id
            await self.db.flush()
            
            # Step 4: Wait for instance to be ready
            conversion.update_progress(40, "Waiting for instance to be ready")
            await self.db.flush()
            
            await self._wait_for_instance_ready(conversion, aws_credential)
            
            # Step 5: Remove default SSH keys
            conversion.update_progress(50, "Removing default SSH keys")
            await self.db.flush()
            
            await self._remove_default_ssh_keys(conversion, aws_credential, key_path)
            
            # Step 6: Configure instance for Docker
            conversion.update_progress(60, "Configuring instance for Docker")
            await self.db.flush()
            
            await self._configure_ec2_instance(conversion, aws_credential)
            
            # Step 7: Pull and run Docker image
            conversion.update_progress(70, "Pulling and running Docker image")
            await self.db.flush()
            
            await self._pull_and_run_docker_image(conversion, aws_credential, docker_image)
            
            # Step 8: Create AMI
            conversion.update_progress(80, "Creating AMI from instance")
            await self.db.flush()
            
            ami_id = await self._create_ami_from_instance(conversion, aws_credential)
            conversion.ami_id = ami_id
            await self.db.flush()
            
            # Step 9: Clean up
            conversion.update_progress(95, "Cleaning up resources")
            await self.db.flush()
            
            await self._cleanup_conversion_resources(conversion, aws_credential, key_path)
            
            # Complete conversion
            conversion.complete_conversion(ami_id)
            await self.db.flush()
            
        except Exception as e:
            logger.error(f"Conversion step failed: {str(e)}")
            conversion.fail_conversion(str(e))
            await self.db.flush()
    
    async def _create_key_pair(
        self,
        conversion: AMIConversion,
        aws_credential: AWSCredential,
        key_name: str
    ) -> str:
        """
        Create a new key pair and save the private key to a file.
        
        Args:
            conversion: Conversion object
            aws_credential: AWS credential object
            key_name: Key pair name
            
        Returns:
            Path to the private key file
        """
        try:
            # Get EC2 client
            ec2_client = await self.aws_service.get_boto3_client(
                user_id=conversion.user_id,
                service="ec2",
                credential_id=str(aws_credential.id),
                region=conversion.region
            )
            
            # Check if key pair already exists
            existing_keys = ec2_client.describe_key_pairs()
            for key in existing_keys['KeyPairs']:
                if key['KeyName'] == key_name:
                    logger.info(f"Key pair '{key_name}' already exists.")
                    return f"{key_name}.pem"
            
            # Create new key pair
            response = ec2_client.create_key_pair(KeyName=key_name)
            
            # Save private key to file
            import os
            private_key = response['KeyMaterial']
            key_file_path = f"{key_name}.pem"
            with open(key_file_path, 'w') as key_file:
                key_file.write(private_key)
            
            # Set correct permissions for key file (required by SSH)
            os.chmod(key_file_path, 0o400)  # Read-only by owner
            
            logger.info(f"Created new key pair '{key_name}' and saved to {key_file_path}")
            return key_file_path
            
        except Exception as e:
            logger.error(f"Error creating key pair: {str(e)}")
            raise ConversionError(f"Error creating key pair: {str(e)}")
    
    async def _get_vpc_resources(
        self,
        conversion: AMIConversion,
        aws_credential: AWSCredential
    ) -> tuple:
        """
        Get VPC resources (security group and subnet).
        
        Args:
            conversion: Conversion object
            aws_credential: AWS credential object
            
        Returns:
            Tuple of (security_group_id, subnet_id)
        """
        try:
            # Get EC2 client
            ec2_client = await self.aws_service.get_boto3_client(
                user_id=conversion.user_id,
                service="ec2",
                credential_id=str(aws_credential.id),
                region=conversion.region
            )
            
            # Get default VPC
            vpcs = ec2_client.describe_vpcs(
                Filters=[{'Name': 'is-default', 'Values': ['true']}]
            )
            vpc_id = vpcs['Vpcs'][0]['VpcId']
            
            # Check for existing security group
            group_name = 'snapflow-sg'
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
                    raise Exception("Security group not found")
            except Exception:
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
                Filters=[{'Name': 'vpc-id', 'Values': [vpc_id]}]
            )
            subnet_id = subnets['Subnets'][0]['SubnetId']
            
            return security_group_id, subnet_id
            
        except Exception as e:
            logger.error(f"Error getting VPC resources: {str(e)}")
            raise ConversionError(f"Error getting VPC resources: {str(e)}")
    
    async def _launch_ec2_instance(
        self,
        conversion: AMIConversion,
        docker_image: DockerImage,
        aws_credential: AWSCredential,
        key_name: str,
        security_group_id: str,
        subnet_id: str
    ) -> str:
        """
        Launch EC2 instance for conversion.
        
        Args:
            conversion: Conversion object
            docker_image: Docker image object
            aws_credential: AWS credential object
            key_name: Key pair name
            security_group_id: Security group ID
            subnet_id: Subnet ID
            
        Returns:
            Instance ID
        """
        try:
            # Get EC2 client
            ec2_client = await self.aws_service.get_boto3_client(
                user_id=conversion.user_id,
                service="ec2",
                credential_id=str(aws_credential.id),
                region=conversion.region
            )
            
            # Prepare launch parameters
            launch_params = {
                "ImageId": conversion.base_ami_id or self._get_default_base_ami(docker_image),
                "InstanceType": conversion.instance_type,
                "KeyName": key_name,
                "SecurityGroupIds": [security_group_id],
                "SubnetId": subnet_id,
                "MinCount": 1,
                "MaxCount": 1,
                "TagSpecifications": [
                    {
                        "ResourceType": "instance",
                        "Tags": [
                            {"Key": "Name", "Value": f"snapflow-conversion-{conversion.id}"},
                            {"Key": "SnapFlowConversionId", "Value": str(conversion.id)}
                        ]
                    }
                ]
            }
            
            # Launch instance
            response = ec2_client.run_instances(**launch_params)
            instance_id = response["Instances"][0]["InstanceId"]
            
            # Wait for instance to be running
            waiter = ec2_client.get_waiter("instance_running")
            waiter.wait(InstanceIds=[instance_id])
            
            # Get instance details
            instance_info = ec2_client.describe_instances(InstanceIds=[instance_id])
            instance = instance_info['Reservations'][0]['Instances'][0]
            
            logger.info("Instance is now running")
            logger.info(f"Private IP: {instance.get('PrivateIpAddress', 'N/A')}")
            logger.info(f"Public IP: {instance.get('PublicIpAddress', 'N/A')}")
            logger.info(f"Public DNS: {instance.get('PublicDnsName', 'N/A')}")
            
            return instance_id
            
        except Exception as e:
            logger.error(f"Failed to launch EC2 instance: {str(e)}")
            raise ConversionError(f"Failed to launch EC2 instance: {str(e)}")
    
    async def _wait_for_instance_ready(
        self,
        conversion: AMIConversion,
        aws_credential: AWSCredential
    ):
        """
        Wait for instance to be fully ready (including SSH).
        
        Args:
            conversion: Conversion object
            aws_credential: AWS credential object
        """
        try:
            # Wait for instance to be fully ready (including SSH)
            import time
            time.sleep(60)  # Additional wait for SSH to be ready
            
            # Get instance details including public IP
            ec2_client = await self.aws_service.get_boto3_client(
                user_id=conversion.user_id,
                service="ec2",
                credential_id=str(aws_credential.id),
                region=conversion.region
            )
            
            instance_details = ec2_client.describe_instances(InstanceIds=[conversion.instance_id])
            instance = instance_details['Reservations'][0]['Instances'][0]
            public_ip = instance.get('PublicIpAddress')
            
            if public_ip:
                logger.info(f"Instance public IP: {public_ip}")
            else:
                logger.warning("No public IP assigned to instance. Cannot remove default SSH keys remotely.")
                
        except Exception as e:
            logger.error(f"Failed to wait for instance to be ready: {str(e)}")
            raise ConversionError(f"Failed to wait for instance to be ready: {str(e)}")
    
    async def _remove_default_ssh_keys(
        self,
        conversion: AMIConversion,
        aws_credential: AWSCredential,
        key_path: str
    ):
        """
        Connect to EC2 instance via SSH and remove default SSH keys.
        
        Args:
            conversion: Conversion object
            aws_credential: AWS credential object
            key_path: Path to the private key file
        """
        try:
            # Get instance details including public IP
            ec2_client = await self.aws_service.get_boto3_client(
                user_id=conversion.user_id,
                service="ec2",
                credential_id=str(aws_credential.id),
                region=conversion.region
            )
            
            instance_details = ec2_client.describe_instances(InstanceIds=[conversion.instance_id])
            instance = instance_details['Reservations'][0]['Instances'][0]
            public_ip = instance.get('PublicIpAddress')
            
            if not public_ip:
                logger.warning("No public IP assigned to instance. Cannot remove default SSH keys remotely.")
                return
            
            # Get SSM client for running commands
            ssm_client = await self.aws_service.get_boto3_client(
                user_id=conversion.user_id,
                service="ssm",
                credential_id=str(aws_credential.id),
                region=conversion.region
            )
            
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
            
            # Execute commands
            response = ssm_client.send_command(
                InstanceIds=[conversion.instance_id],
                DocumentName="AWS-RunShellScript",
                Parameters={"commands": commands}
            )
            
            # Wait for command to complete
            command_id = response["Command"]["CommandId"]
            waiter = ssm_client.get_waiter("command_executed")
            waiter.wait(CommandId=command_id, InstanceId=conversion.instance_id)
            
            logger.info("Successfully removed default SSH keys from the instance")
            
        except Exception as e:
            logger.error(f"Error removing default SSH keys: {str(e)}")
            # Don't raise error as this is not critical
    
    async def _configure_ec2_instance(
        self,
        conversion: AMIConversion,
        aws_credential: AWSCredential
    ):
        """
        Configure EC2 instance for Docker.
        
        Args:
            conversion: Conversion object
            aws_credential: AWS credential object
        """
        try:
            # Get EC2 client
            ec2_client = await self.aws_service.get_boto3_client(
                user_id=conversion.user_id,
                service="ec2",
                credential_id=str(aws_credential.id),
                region=conversion.region
            )
            
            # Install Docker
            user_data = conversion.get_user_data_dict() or {}
            default_user_data = """#!/bin/bash
yum update -y
yum install -y docker
systemctl start docker
systemctl enable docker
usermod -a -G docker ec2-user
"""
            
            # Merge with existing user data
            if "commands" in user_data:
                user_data["commands"].extend(default_user_data.split("\n"))
            else:
                user_data["commands"] = default_user_data.split("\n")
            
            # Update instance with user data
            # Note: This would typically be done at launch time
            # For now, we'll just log it
            logger.info(f"Configuring instance {conversion.instance_id} with Docker")
            
        except Exception as e:
            logger.error(f"Failed to configure EC2 instance: {str(e)}")
            raise ConversionError(f"Failed to configure EC2 instance: {str(e)}")
    
    async def _pull_and_run_docker_image(
        self,
        conversion: AMIConversion,
        aws_credential: AWSCredential,
        docker_image: DockerImage
    ):
        """
        Pull and run Docker image on the instance.
        
        Args:
            conversion: Conversion object
            aws_credential: AWS credential object
            docker_image: Docker image object
        """
        try:
            # Get SSM client for running commands
            ssm_client = await self.aws_service.get_boto3_client(
                user_id=conversion.user_id,
                service="ssm",
                credential_id=str(aws_credential.id),
                region=conversion.region
            )
            
            # Pull Docker image
            pull_command = f"docker pull {docker_image.get_full_image_name()}"
            
            response = ssm_client.send_command(
                InstanceIds=[conversion.instance_id],
                DocumentName="AWS-RunShellScript",
                Parameters={"commands": [pull_command]}
            )
            
            # Wait for command to complete
            command_id = response["Command"]["CommandId"]
            waiter = ssm_client.get_waiter("command_executed")
            waiter.wait(CommandId=command_id, InstanceId=conversion.instance_id)
            
            # Run Docker container
            run_command = f"docker run -d --name snapflow-conversion {docker_image.get_full_image_name()} echo 'Container started'"
            
            response = ssm_client.send_command(
                InstanceIds=[conversion.instance_id],
                DocumentName="AWS-RunShellScript",
                Parameters={"commands": [run_command]}
            )
            
            # Wait for command to complete
            command_id = response["Command"]["CommandId"]
            waiter = ssm_client.get_waiter("command_executed")
            waiter.wait(CommandId=command_id, InstanceId=conversion.instance_id)
            
        except Exception as e:
            logger.error(f"Failed to pull and run Docker image: {str(e)}")
            raise ConversionError(f"Failed to pull and run Docker image: {str(e)}")
    
    async def _create_ami_from_instance(
        self,
        conversion: AMIConversion,
        aws_credential: AWSCredential
    ) -> str:
        """
        Create AMI from EC2 instance.
        
        Args:
            conversion: Conversion object
            aws_credential: AWS credential object
            
        Returns:
            AMI ID
        """
        try:
            # Get EC2 client
            ec2_client = await self.aws_service.get_boto3_client(
                user_id=conversion.user_id,
                service="ec2",
                credential_id=str(aws_credential.id),
                region=conversion.region
            )
            
            # Get Docker image
            docker_image = await self._get_docker_image_by_id(
                conversion.user_id, conversion.docker_image_id
            )
            
            # Create AMI
            ami_name = conversion.ami_name or f"snapflow-{docker_image.image_name}-{docker_image.image_tag}-{uuid.uuid4().hex[:8]}"
            ami_description = conversion.ami_description or f"AMI created from Docker image {docker_image.get_full_image_name()}"
            
            response = ec2_client.create_image(
                InstanceId=conversion.instance_id,
                Name=ami_name,
                Description=ami_description,
                NoReboot=True
            )
            
            ami_id = response["ImageId"]
            
            # Wait for AMI to be available
            waiter = ec2_client.get_waiter("image_available")
            waiter.wait(ImageIds=[ami_id])
            
            # Add tags to AMI
            tags = conversion.get_tags_dict() or {}
            tags.update({
                "Name": ami_name,
                "SnapFlowConversionId": str(conversion.id),
                "SourceDockerImage": docker_image.get_full_image_name()
            })
            
            ec2_client.create_tags(
                Resources=[ami_id],
                Tags=[{"Key": k, "Value": v} for k, v in tags.items()]
            )
            
            return ami_id
            
        except Exception as e:
            logger.error(f"Failed to create AMI: {str(e)}")
            raise ConversionError(f"Failed to create AMI: {str(e)}")
    
    async def _cleanup_conversion_resources(
        self,
        conversion: AMIConversion,
        aws_credential: AWSCredential,
        key_path: str
    ):
        """
        Clean up resources used during conversion.
        
        Args:
            conversion: Conversion object
            aws_credential: AWS credential object
            key_path: Path to the private key file
        """
        try:
            # Get EC2 client
            ec2_client = await self.aws_service.get_boto3_client(
                user_id=conversion.user_id,
                service="ec2",
                credential_id=str(aws_credential.id),
                region=conversion.region
            )
            
            # Terminate EC2 instance
            if conversion.instance_id:
                ec2_client.terminate_instances(InstanceIds=[conversion.instance_id])
                
                # Wait for instance to be terminated
                waiter = ec2_client.get_waiter("instance_terminated")
                waiter.wait(InstanceIds=[conversion.instance_id])
            
            # Delete key pair
            key_name = f"snapflow-key-{conversion.id[:8]}"
            try:
                ec2_client.delete_key_pair(KeyName=key_name)
                logger.info(f"Deleted key pair: {key_name}")
            except Exception as e:
                logger.warning(f"Failed to delete key pair {key_name}: {str(e)}")
            
            # Remove key file
            try:
                import os
                if os.path.exists(key_path):
                    os.remove(key_path)
                    logger.info(f"Removed key file: {key_path}")
            except Exception as e:
                logger.warning(f"Failed to remove key file {key_path}: {str(e)}")
            
        except Exception as e:
            logger.error(f"Failed to clean up conversion resources: {str(e)}")
            # Don't raise error as cleanup is not critical
    
    def _get_default_base_ami(self, docker_image: DockerImage) -> str:
        """
        Get default base AMI for a Docker image.
        
        Args:
            docker_image: Docker image object
            
        Returns:
            Default base AMI ID
        """
        # This would typically select an appropriate base AMI based on the Docker image
        # For now, return a common Ubuntu AMI
        return "ami-0c55b159cbfafe1f0"  # Ubuntu 20.04 LTS
    
    # Helper methods
    
    async def _get_conversion_by_id(self, conversion_id: str) -> Optional[AMIConversion]:
        """Get conversion by ID."""
        result = await self.db.execute(
            select(AMIConversion).where(AMIConversion.id == conversion_id)
        )
        return result.scalar_one_or_none()
    
    async def _get_docker_image_by_id(
        self,
        user_id: str,
        docker_image_id: str
    ) -> Optional[DockerImage]:
        """Get Docker image by user ID and image ID."""
        result = await self.db.execute(
            select(DockerImage)
            .where(DockerImage.user_id == user_id)
            .where(DockerImage.id == docker_image_id)
            .where(DockerImage.is_active == True)
        )
        return result.scalar_one_or_none()
    
    async def _get_aws_credential_by_id(
        self,
        user_id: str,
        aws_credential_id: str
    ) -> Optional[AWSCredential]:
        """Get AWS credential by user ID and credential ID."""
        result = await self.db.execute(
            select(AWSCredential)
            .where(AWSCredential.user_id == user_id)
            .where(AWSCredential.id == aws_credential_id)
            .where(AWSCredential.is_active == True)
        )
        return result.scalar_one_or_none()
    
    def _conversion_to_dict(self, conversion: AMIConversion) -> Dict[str, Any]:
        """Convert conversion to dictionary."""
        return {
            "id": str(conversion.id),
            "docker_image_id": str(conversion.docker_image_id),
            "aws_credential_id": str(conversion.aws_credential_id),
            "conversion_name": conversion.conversion_name,
            "base_ami_id": conversion.base_ami_id,
            "instance_type": conversion.instance_type,
            "instance_id": conversion.instance_id,
            "ami_id": conversion.ami_id,
            "ami_name": conversion.ami_name,
            "ami_description": conversion.ami_description,
            "status": conversion.status,
            "error_message": conversion.error_message,
            "progress_percentage": conversion.progress_percentage,
            "current_step": conversion.current_step,
            "total_steps": conversion.total_steps,
            "region": conversion.region,
            "availability_zone": conversion.availability_zone,
            "subnet_id": conversion.subnet_id,
            "security_group_id": conversion.security_group_id,
            "key_pair_name": conversion.key_pair_name,
            "tags": conversion.get_tags_dict(),
            "user_data": conversion.user_data,
            "started_at": conversion.started_at.isoformat() if conversion.started_at else None,
            "completed_at": conversion.completed_at.isoformat() if conversion.completed_at else None,
            "created_at": conversion.created_at.isoformat(),
            "updated_at": conversion.updated_at.isoformat()
        }