import boto3
import os
import time
import json
from botocore.exceptions import ClientError
from typing import List, Dict, Any, Optional

# Boto3 stubs for type hinting
from types_boto3_ec2 import EC2Client
from types_boto3_iam import IAMClient
from types_boto3_s3 import S3Client
from types_boto3_marketplace_catalog import MarketplaceCatalogClient

# Assumes a local.py file with credentials for demonstration
import local

# --- Marketplace Operations (Separated into Steps) ---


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
                    f"Change set '{change_name}' failed. Reason: {failure_desc} | Errors: {error_list}"
                )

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


def step_3_add_ami_delivery_option(
    marketplace_client: MarketplaceCatalogClient, product_id: str, product_type: str,
    version_title: str, ami_id: str, role_arn: str, user_name: str, os_name: str, os_version: str, dry_run: bool = False
):
    """
    Adds the technical AMI details to the product.
    *** AMI VERIFICATION AND SCANNING HAPPENS AT THIS STEP. ***
    """
    payload = {
        "Catalog": "AWSMarketplace",
        "ChangeSet": [
            {
                "ChangeType": "AddDeliveryOptions",
                "Entity": {"Type": product_type, "Identifier": product_id},
                "DetailsDocument": {
                    "Version": {"VersionTitle": version_title},
                    "DeliveryOptions": [
                        {
                            "Details": {
                                "AmiDeliveryOptionDetails": {
                                    "AmiSource": {
                                        "AmiId": ami_id,
                                        "AccessRoleArn": role_arn,
                                        "UserName": user_name,
                                        "OperatingSystemName": os_name,
                                        "OperatingSystemVersion": os_version,
                                    }
                                }
                            }
                        }
                    ],
                },
            }
        ],
    }
    _start_and_monitor_changeset(
        marketplace_client, payload, "Add AMI Delivery Option (Verification Step)", dry_run)


def step_4_add_pricing_dimensions(
    marketplace_client: MarketplaceCatalogClient, product_id: str, product_type: str, dimensions: List[Dict[str, Any]], dry_run: bool = False
):
    """
    Adds pricing dimensions to the product (e.g., hourly rates).
    """
    payload = {
        "Catalog": "AWSMarketplace",
        "ChangeSet": [
            {
                "ChangeType": "AddDimensions",
                "Entity": {"Type": product_type, "Identifier": product_id},
                "DetailsDocument": dimensions,
            }
        ],
    }
    _start_and_monitor_changeset(
        marketplace_client, payload, "Add Pricing Dimensions", dry_run)


def step_5_release_product(
    marketplace_client: MarketplaceCatalogClient, product_id: str, product_type: str, dry_run: bool = False
):
    """
    Publishes the completed Draft product to a 'Limited' state, making it ready for use.
    This performs a final validation of the entire product entity.
    """
    payload = {
        "Catalog": "AWSMarketplace",
        "ChangeSet": [
            {
                "ChangeType": "ReleaseProduct",
                "Entity": {"Type": product_type, "Identifier": product_id},
                "DetailsDocument": {},  # ReleaseProduct takes no details
            }
        ],
    }
    _start_and_monitor_changeset(
        marketplace_client, payload, "Release Product to Limited State", dry_run)


# --- Utility and Helper Functions (from original script) ---

def get_session(region_name: str = local.region_name) -> boto3.Session:
    return boto3.Session(
        aws_access_key_id=local.aws_access_key_id,
        aws_secret_access_key=local.aws_secret_access_key,
        region_name=region_name,
    )


def get_marketplace_client() -> MarketplaceCatalogClient:
    session = get_session(region_name="us-east-1")
    return session.client("marketplace-catalog")


def build_product_update_payload(
    product_title: str,
    short_description: str,
    long_description: str,
    product_highlights: List[str],
    logo_s3_url: str,
    support_description: str,
    categories: List[str],
    search_keywords: List[str],
    additional_resources: List[Dict[str, str]],
) -> Dict[str, Any]:
    return {
        "ProductTitle": product_title,
        "ShortDescription": short_description,
        "LongDescription": long_description,
        "LogoUrl": logo_s3_url,
        "Highlights": product_highlights,
        "SupportDescription": support_description,
        "Categories": categories,
        "SearchKeywords": search_keywords,
        "AdditionalResources": additional_resources,
    }


if __name__ == "__main__":
    # --- Configuration ---
    # Set to True to print payloads without making API calls.
    # Set to False to execute the full workflow against AWS.
    DRY_RUN = True

    # --- Product and AMI Details (Customize these values) ---
    ACCOUNT_ID = "393556365467"  # Replace with your AWS Account ID
    PRODUCT_TYPE = "AmiProduct@1.0"
    PRODUCT_TITLE = "My Awesome RHEL 9 Product"
    AMI_ID = "ami-09e39aa85cbcc1034"  # Replace with your actual AMI ID
    AMI_REGION = "eu-north-1"  # The region where your AMI exists

    # --- Main Orchestration ---
    marketplace_client = get_marketplace_client()

    try:
        # STEP 1: Create a Draft Product
        # This creates the product entity and returns its unique ID.
        product_id = step_1_create_draft_product(
            marketplace_client,
            product_type=PRODUCT_TYPE,
            product_title=PRODUCT_TITLE,
            dry_run=DRY_RUN
        )

        if not product_id:
            raise Exception(
                "Failed to get a Product ID from Step 1. Aborting.")

        print(f"Successfully created Draft Product with ID: {product_id}")

        # STEP 2: Populate Product Metadata
        # Build the detailed information payload.
        info_details_doc = build_product_update_payload(
            product_title=PRODUCT_TITLE,
            short_description="This is the short description for my awesome product.",
            long_description="This is the much longer, more detailed description of the product, outlining its key features and benefits for the customer.",
            product_highlights=["Highlight 1: Super Fast",
                                "Highlight 2: Very Secure", "Highlight 3: Easy to Use"],
            # Replace
            logo_s3_url=f"https://your-public-bucket.s3.{AMI_REGION}.amazonaws.com/assets/product_logo.png",
            support_description="24/7 support is available via email at support@example.com.",  # Replace
            categories=["Operating Systems", "Network Infrastructure"],
            search_keywords=["Custom RHEL", "Secure Linux", "Awesome"],
            additional_resources=[
                {"Text": "User Guide", "Url": "https://example.com/guide"}]  # Replace
        )
        step_2_update_product_information(
            marketplace_client,
            product_id=product_id,
            product_type=PRODUCT_TYPE,
            details_doc=info_details_doc,
            dry_run=DRY_RUN
        )

        # STEP 3: Add the AMI Version (This is the verification step)
        # This is where AWS scans your AMI for security and policy compliance.
        step_3_add_ami_delivery_option(
            marketplace_client,
            product_id=product_id,
            product_type=PRODUCT_TYPE,
            version_title="1.0.0",
            ami_id=AMI_ID,
            role_arn=f"arn:aws:iam::{ACCOUNT_ID}:role/AMIMarketplaceRole",
            user_name="ec2-user",
            os_name="Red Hat Enterprise Linux",
            os_version="9",
            dry_run=DRY_RUN
        )

        # STEP 4: Add Pricing
        # Define how customers will be charged.
        pricing_dimensions = [
            {
                "Description": "Hourly usage rate for t3.micro instance.",
                "Key": "t3micro",  # Unique key for this dimension
                "Unit": "Hrs",
                "Name": "t3.micro Usage",
                "Types": ["Metered"]
            }
        ]
        step_4_add_pricing_dimensions(
            marketplace_client,
            product_id=product_id,
            product_type=PRODUCT_TYPE,
            dimensions=pricing_dimensions,
            dry_run=DRY_RUN
        )

        # STEP 5: Release the Product to 'Limited' State
        # This makes the product ready for private offers or a final push to public visibility.
        step_5_release_product(
            marketplace_client,
            product_id=product_id,
            product_type=PRODUCT_TYPE,
            dry_run=DRY_RUN
        )

        print("\n🎉 Full product creation workflow completed successfully!")
        print(f"Product '{product_id}' is now in 'Limited' state.")

    except Exception as e:
        print(f"\nAn error occurred during the workflow: {e}")
