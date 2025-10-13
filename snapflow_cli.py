#!/usr/bin/env python3
"""
SnapFlow CLI - Interactive command-line interface for SnapFlow API
"""

import json
import os
import sys
import asyncio
import requests
import getpass
from typing import Optional, Dict, Any, List
from dataclasses import dataclass
from datetime import datetime
import uuid

# Rich library for beautiful CLI output
try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.prompt import Prompt, Confirm
    from rich.progress import Progress, SpinnerColumn, TextColumn
    from rich.tree import Tree
    from rich.syntax import Syntax
    from rich.markdown import Markdown
    RICH_AVAILABLE = True
except ImportError:
    print("Rich library not found. Install with: pip install rich")
    RICH_AVAILABLE = False
    sys.exit(1)


@dataclass
class APIConfig:
    """Configuration for API connection."""
    base_url: str = "http://localhost:8000"
    token: Optional[str] = None
    refresh_token: Optional[str] = None


class SnapFlowCLI:
    """Main CLI class for SnapFlow API interaction."""

    def __init__(self):
        self.config = APIConfig()
        self.session = requests.Session()
        self.console = Console() if RICH_AVAILABLE else None
        self.session_file = os.path.expanduser("~/.snapflow_session.json")
        self.load_session()

    def load_session(self):
        """Load saved session from file."""
        try:
            if os.path.exists(self.session_file):
                with open(self.session_file, 'r') as f:
                    session_data = json.load(f)
                    self.config.token = session_data.get('token')
                    self.config.refresh_token = session_data.get('refresh_token')
                    self.config.base_url = session_data.get('base_url', 'http://localhost:8000')

                if self.config.token:
                    self.session.headers.update({
                        'Authorization': f'Bearer {self.config.token}'
                    })
                    # Validate session by checking API health
                    if self.validate_session():
                        if self.console:
                            self.console.print("[green]✓[/green] Session restored and validated")
                    else:
                        # Try to refresh token
                        if self.refresh_access_token():
                            if self.console:
                                self.console.print("[green]✓[/green] Session refreshed and restored")
                        else:
                            # Clear invalid session
                            self.clear_session()
                            if self.console:
                                self.console.print("[yellow]Session expired. Please login again.[/yellow]")
        except Exception as e:
            if self.console:
                self.console.print(f"[yellow]Warning:[/yellow] Could not load session: {e}")

    def save_session(self):
        """Save current session to file."""
        try:
            session_data = {
                'token': self.config.token,
                'refresh_token': self.config.refresh_token,
                'base_url': self.config.base_url,
                'saved_at': datetime.now().isoformat(),
                'user_agent': 'SnapFlow CLI'
            }
            with open(self.session_file, 'w') as f:
                json.dump(session_data, f, indent=2)
        except Exception as e:
            if self.console:
                self.console.print(f"[yellow]Warning:[/yellow] Could not save session: {e}")

    def clear_session(self):
        """Clear saved session."""
        try:
            if os.path.exists(self.session_file):
                os.remove(self.session_file)
            self.config.token = None
            self.config.refresh_token = None
            self.session.headers.pop('Authorization', None)
        except Exception as e:
            if self.console:
                self.console.print(f"[yellow]Warning:[/yellow] Could not clear session: {e}")

    def set_api_url(self):
        """Configure API base URL."""
        current_url = self.config.base_url
        new_url = Prompt.ask("Enter API base URL", default=current_url)
        if new_url != current_url:
            self.config.base_url = new_url.rstrip('/')
            if self.console:
                self.console.print(f"[green]✓[/green] API URL set to: {self.config.base_url}")

    def make_request(self, method: str, endpoint: str, **kwargs) -> Optional[Dict[Any, Any]]:
        """Make HTTP request to API with error handling."""
        url = f"{self.config.base_url}{endpoint}"

        try:
            response = self.session.request(method, url, **kwargs)

            if response.status_code == 401:
                # Try to refresh token
                if self.refresh_token:
                    if self.refresh_access_token():
                        # Retry request with new token
                        response = self.session.request(method, url, **kwargs)
                    else:
                        self.clear_session()
                        if self.console:
                            self.console.print("[red]Session expired. Please login again.[/red]")
                        return None

            response.raise_for_status()
            return response.json()

        except requests.exceptions.ConnectionError:
            if self.console:
                self.console.print(f"[red]✗[/red] Cannot connect to API at {url}")
            return None
        except requests.exceptions.HTTPError as e:
            if self.console:
                self.console.print(f"[red]✗[/red] HTTP {e.response.status_code}: {e.response.text}")
            return None
        except Exception as e:
            if self.console:
                self.console.print(f"[red]✗[/red] Request failed: {e}")
            return None

    def validate_session(self) -> bool:
        """Validate current session by checking with API."""
        try:
            response = self.make_request("GET", "/api/v1/auth/me")
            return response is not None
        except Exception:
            return False

    def refresh_access_token(self) -> bool:
        """Refresh access token using refresh token."""
        if not self.config.refresh_token:
            return False

        data = {
            "refresh_token": self.config.refresh_token
        }

        response = self.make_request("POST", "/api/v1/auth/refresh", json=data)

        if response and 'access_token' in response:
            self.config.token = response['access_token']
            self.session.headers.update({
                'Authorization': f'Bearer {self.config.token}'
            })
            self.save_session()
            return True

        return False

    def register_user(self):
        """Register a new user with default admin credentials."""
        if self.console:
            self.console.print("\n[bold blue]📝 Register Default Admin User[/bold blue]")
            self.console.print("=" * 50)
            self.console.print("[yellow]Automatically registering admin user with default credentials:[/yellow]")
            self.console.print("• Email: [cyan]admin@gmail.com[/cyan]")
            self.console.print("• Username: [cyan]admin[/cyan]")
            self.console.print("• Password: [cyan]Pass123*[/cyan]")
            self.console.print("")

        # Use default admin credentials
        email = "admin@gmail.com"
        username = "admin"
        password = "Pass123*"
        full_name = "Default Admin"

        data = {
            "email": email,
            "username": username,
            "password": password,
            "full_name": full_name
        }

        if self.console:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=self.console
            ) as progress:
                task = progress.add_task("Registering user...", total=None)
                response = self.make_request("POST", "/api/v1/auth/register", json=data)
        else:
            response = self.make_request("POST", "/api/v1/auth/register", json=data)

        if response:
            # Handle both response formats (direct tokens or nested in 'tokens' key)
            if 'tokens' in response:
                self.config.token = response['tokens']['access_token']
                self.config.refresh_token = response['tokens']['refresh_token']
            else:
                self.config.token = response['access_token']
                self.config.refresh_token = response['refresh_token']
            
            self.session.headers.update({
                'Authorization': f'Bearer {self.config.token}'
            })
            self.save_session()

            if self.console:
                self.console.print(f"[green]✓[/green] Admin user registered successfully!")
                self.console.print(f"[green]✓[/green] Username: {response['user']['username']}")
                self.console.print(f"[green]✓[/green] Email: {response['user']['email']}")
                self.console.print("[yellow]💡 You can now use these credentials to login from the CLI.[/yellow]")
        else:
            if self.console:
                self.console.print("[yellow]ℹ️[/yellow] Admin user registration failed or user already exists.")
                self.console.print("[yellow]💡 Try logging in with the default admin credentials:[/yellow]")
                self.console.print("• Email: [cyan]admin@gmail.com[/cyan]")
                self.console.print("• Password: [cyan]Pass123*[/cyan]")

    def login_user(self):
        """Login existing user."""
        if self.console:
            self.console.print("\n[bold blue]🔐 Login[/bold blue]")
            self.console.print("=" * 50)
            self.console.print("[yellow]Default admin credentials available:[/yellow]")
            self.console.print("• Email: [cyan]admin@gmail.com[/cyan] (press Enter)")
            self.console.print("• Password: [cyan]Pass123*[/cyan] (type it)")
            self.console.print("")

        email = Prompt.ask("Email", default="admin@gmail.com")
        password = getpass.getpass("Password: ")

        data = {
            "email": email,
            "password": password
        }

        if self.console:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=self.console
            ) as progress:
                task = progress.add_task("Logging in...", total=None)
                response = self.make_request("POST", "/api/v1/auth/login", json=data)
        else:
            response = self.make_request("POST", "/api/v1/auth/login", json=data)

        if response:
            # Handle both response formats (direct tokens or nested in 'tokens' key)
            if 'tokens' in response:
                self.config.token = response['tokens']['access_token']
                self.config.refresh_token = response['tokens']['refresh_token']
            else:
                self.config.token = response['access_token']
                self.config.refresh_token = response['refresh_token']
            
            self.session.headers.update({
                'Authorization': f'Bearer {self.config.token}'
            })
            self.save_session()

            if self.console:
                self.console.print(f"[green]✓[/green] Login successful! Welcome back, {response['user']['username']}")

    def logout_user(self):
        """Logout user."""
        response = self.make_request("POST", "/api/v1/auth/logout")
        self.clear_session()

        if response:
            if self.console:
                self.console.print("[green]✓[/green] Logged out successfully")

    def parse_docker_image(self):
        """Parse Docker registry page using LLM."""
        if self.console:
            self.console.print("\n[bold blue]🐳 Parse Docker Image[/bold blue]")
            self.console.print("=" * 50)

        registry_url = Prompt.ask("Docker registry URL",
                                 default="https://hub.docker.com/r/ubuntu/tags")

        # Get available LLM providers
        providers_response = self.make_request("GET", "/api/v1/docker/llm-providers")
        if providers_response and 'providers' in providers_response:
            if self.console:
                table = Table(title="Available LLM Providers")
                table.add_column("No.", style="cyan", width=4)
                table.add_column("Name", style="cyan")
                table.add_column("Description", style="white")

                for i, provider in enumerate(providers_response['providers'], 1):
                    table.add_row(str(i), provider['name'], provider['description'])

                self.console.print(table)

                # Create a numbered choice prompt
                provider_choices = [str(i) for i in range(1, len(providers_response['providers']) + 1)]
                provider_choice = Prompt.ask(
                    "Choose LLM provider (enter number)",
                    choices=provider_choices,
                    default="1"
                )
                
                # Map the number back to the provider name
                provider_index = int(provider_choice) - 1
                llm_provider = providers_response['providers'][provider_index]['name']
        else:
            llm_provider = "openrouter"  # default

        data = {
            "registry_url": registry_url,
            "llm_provider": llm_provider
        }

        if self.console:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=self.console
            ) as progress:
                task = progress.add_task("Parsing Docker registry page...", total=None)
                response = self.make_request("POST", "/api/v1/docker/parse", json=data)
        else:
            response = self.make_request("POST", "/api/v1/docker/parse", json=data)

        if response:
            if self.console:
                self.console.print("\n[green]✓[/green] Docker image parsed successfully!")

                # Display parsed information
                panel_content = f"""
[bold]Image Name:[/bold] {response['image_name']}
[bold]Image Tag:[/bold] {response['image_tag']}
[bold]Registry Type:[/bold] {response['registry_type']}
[bold]LLM Provider:[/bold] {response['llm_provider']}

[bold]Parsed Details:[/bold]
"""
                for key, value in response['parsed_data'].items():
                    panel_content += f"• {key.replace('_', ' ').title()}: {value}\n"

                panel = Panel(panel_content.strip(), title="🐳 Docker Image Information", border_style="green")
                self.console.print(panel)

                # Ask if user wants to create AMI conversion
                if Confirm.ask("Would you like to create an AMI conversion from this Docker image?"):
                    self.create_ami_conversion(response['id'])

    def create_ami_conversion(self, docker_image_id: str):
        """Create AMI conversion from Docker image."""
        if self.console:
            self.console.print("\n[bold blue]🔄 Create AMI Conversion[/bold blue]")
            self.console.print("=" * 50)

        # Get AWS regions
        regions = ["us-east-1", "us-west-2", "eu-west-1", "ap-southeast-1"]
        region = Prompt.ask("Target AWS region", choices=regions, default="us-east-1")

        # Get instance types
        instance_types = ["t2.micro", "t2.small", "t2.medium", "t3.micro", "t3.small"]
        instance_type = Prompt.ask("Instance type for conversion", choices=instance_types, default="t2.micro")

        data = {
            "docker_image_id": docker_image_id,
            "target_region": region,
            "instance_type": instance_type,
            "conversion_name": f"conversion-{docker_image_id[:8]}-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        }

        if self.console:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=self.console
            ) as progress:
                task = progress.add_task("Starting AMI conversion...", total=None)
                response = self.make_request("POST", "/api/v1/conversions", json=data)
        else:
            response = self.make_request("POST", "/api/v1/conversions", json=data)

        if response:
            if self.console:
                self.console.print(f"\n[green]✓[/green] AMI conversion started!")
                self.console.print(f"[bold]Conversion ID:[/bold] {response['id']}")
                self.console.print(f"[bold]Status:[/bold] {response['status']}")

                # Ask if user wants to create marketplace product
                if Confirm.ask("Would you like to create a marketplace product from this conversion?"):
                    self.create_marketplace_product(response['id'])

    def create_marketplace_product(self, conversion_id: str):
        """Create marketplace product from AMI conversion."""
        if self.console:
            self.console.print("\n[bold blue]🏪 Create Marketplace Product[/bold blue]")
            self.console.print("=" * 50)

        product_title = Prompt.ask("Product title")
        short_description = Prompt.ask("Short description")

        if self.console:
            self.console.print("[yellow]Enter long description (press Enter twice to finish):[/yellow]")
            long_description_lines = []
            while True:
                line = input()
                if line == "" and len(long_description_lines) > 0 and long_description_lines[-1] == "":
                    break
                long_description_lines.append(line)
            long_description = "\n".join(long_description_lines).strip()
        else:
            long_description = input("Long description: ")

        # Pricing model
        pricing_models = ["BYOL", "FL"]
        pricing_model = Prompt.ask("Pricing model", choices=pricing_models, default="BYOL")

        data = {
            "ami_conversion_id": conversion_id,
            "product_title": product_title,
            "short_description": short_description,
            "long_description": long_description,
            "product_highlights": [],
            "categories": ["Software Infrastructure"],
            "search_keywords": [],
            "pricing_model": pricing_model,
            "region_availability": ["us-east-1"],
            "version_title": "v1.0"
        }

        if self.console:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=self.console
            ) as progress:
                task = progress.add_task("Creating marketplace product...", total=None)
                response = self.make_request("POST", "/api/v1/marketplace/products", json=data)
        else:
            response = self.make_request("POST", "/api/v1/marketplace/products", json=data)

        if response:
            if self.console:
                self.console.print(f"\n[green]✓[/green] Marketplace product created!")
                self.console.print(f"[bold]Product ID:[/bold] {response['id']}")
                self.console.print(f"[bold]Title:[/bold] {response['product_title']}")
                self.console.print(f"[bold]Status:[/bold] {response['status']}")

                if Confirm.ask("Would you like to submit this product to AWS Marketplace?"):
                    self.submit_marketplace_product(response['id'])

    def submit_marketplace_product(self, product_id: str):
        """Submit marketplace product to AWS Marketplace."""
        if self.console:
            self.console.print("\n[bold blue]🚀 Submit to AWS Marketplace[/bold blue]")
            self.console.print("=" * 50)

        data = {
            "product_id": product_id
        }

        if self.console:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=self.console
            ) as progress:
                task = progress.add_task("Submitting to AWS Marketplace...", total=None)
                response = self.make_request("POST", f"/api/v1/marketplace/products/{product_id}/submit", json=data)
        else:
            response = self.make_request("POST", f"/api/v1/marketplace/products/{product_id}/submit", json=data)

        if response:
            if self.console:
                self.console.print(f"\n[green]✓[/green] Product submitted to AWS Marketplace!")
                self.console.print(f"[bold]Submission ID:[/bold] {response.get('submission_id', 'N/A')}")
                self.console.print(f"[bold]Status:[/bold] {response.get('status', 'submitted')}")

    def list_docker_images(self):
        """List user's Docker images."""
        if self.console:
            self.console.print("\n[bold blue]📋 Your Docker Images[/bold blue]")
            self.console.print("=" * 50)

        response = self.make_request("GET", "/api/v1/docker/")

        if response and 'images' in response:
            if not response['images']:
                if self.console:
                    self.console.print("[yellow]No Docker images found. Parse some images first![/yellow]")
                return

            if self.console:
                table = Table(title="Docker Images")
                table.add_column("ID", style="cyan", no_wrap=True)
                table.add_column("Name", style="magenta")
                table.add_column("Tag", style="green")
                table.add_column("Registry", style="blue")
                table.add_column("Created", style="yellow")

                for image in response['images']:
                    created_at = datetime.fromisoformat(image['created_at'].replace('Z', '+00:00')).strftime('%Y-%m-%d %H:%M')
                    table.add_row(
                        image['id'][:8] + "...",
                        image['image_name'],
                        image['image_tag'],
                        image['registry_type'],
                        created_at
                    )

                self.console.print(table)

                # Ask if user wants to view details
                image_choice = Prompt.ask("Enter image ID to view details (or press Enter to skip)", default="")
                if image_choice:
                    self.view_docker_image_details(image_choice)

    def view_docker_image_details(self, image_id: str):
        """View detailed information about a Docker image."""
        response = self.make_request("GET", f"/api/v1/docker/{image_id}")

        if response:
            if self.console:
                panel_content = f"""
[bold]Image ID:[/bold] {response['id']}
[bold]Name:[/bold] {response['image_name']}
[bold]Tag:[/bold] {response['image_tag']}
[bold]Registry Type:[/bold] {response['registry_type']}
[bold]Registry URL:[/bold] {response['registry_url']}
[bold]LLM Provider:[/bold] {response['llm_provider']}
[bold]Created:[/bold] {response['created_at']}

[bold]Architecture:[/bold] {response.get('architecture', 'N/A')}
[bold]OS Type:[/bold] {response.get('os_type', 'N/A')}
[bold]Size:[/bold] {response.get('image_size', 'N/A')}

[bold]Description:[/bold] {response.get('description', 'N/A')}

[bold]Parsed Data:[/bold]
"""
                for key, value in response['parsed_data'].items():
                    panel_content += f"• {key.replace('_', ' ').title()}: {value}\n"

                panel = Panel(panel_content.strip(), title=f"🐳 {response['image_name']}:{response['image_tag']}", border_style="blue")
                self.console.print(panel)

    def list_marketplace_products(self):
        """List user's marketplace products."""
        if self.console:
            self.console.print("\n[bold blue]🏪 Your Marketplace Products[/bold blue]")
            self.console.print("=" * 50)

        response = self.make_request("GET", "/api/v1/marketplace/products")

        if response and 'products' in response:
            if not response['products']:
                if self.console:
                    self.console.print("[yellow]No marketplace products found. Create some products first![/yellow]")
                return

            if self.console:
                table = Table(title="Marketplace Products")
                table.add_column("ID", style="cyan", no_wrap=True)
                table.add_column("Title", style="magenta")
                table.add_column("Status", style="green")
                table.add_column("Pricing", style="blue")
                table.add_column("Created", style="yellow")

                for product in response['products']:
                    created_at = datetime.fromisoformat(product['created_at'].replace('Z', '+00:00')).strftime('%Y-%m-%d %H:%M')
                    table.add_row(
                        product['id'][:8] + "...",
                        product['product_title'],
                        product['status'],
                        product.get('pricing_model', 'N/A'),
                        created_at
                    )

                self.console.print(table)

                # Ask if user wants to view details
                product_choice = Prompt.ask("Enter product ID to view details (or press Enter to skip)", default="")
                if product_choice:
                    self.view_marketplace_product_details(product_choice)

    def view_marketplace_product_details(self, product_id: str):
        """View detailed information about a marketplace product."""
        response = self.make_request("GET", f"/api/v1/marketplace/products/{product_id}")

        if response:
            if self.console:
                panel_content = f"""
[bold]Product ID:[/bold] {response['id']}
[bold]Title:[/bold] {response['product_title']}
[bold]Status:[/bold] {response['status']}
[bold]Pricing Model:[/bold] {response.get('pricing_model', 'N/A')}
[bold]Version:[/bold] {response.get('version_title', 'N/A')}

[bold]Short Description:[/bold]
{response['short_description']}

[bold]Long Description:[/bold]
{response.get('long_description', 'N/A')[:200]}...

[bold]Categories:[/bold] {', '.join(response.get('categories', []))}
[bold]Available Regions:[/bold] {', '.join(response.get('region_availability', []))}
[bold]Created:[/bold] {response['created_at']}
"""

                panel = Panel(panel_content.strip(), title=f"🏪 {response['product_title']}", border_style="green")
                self.console.print(panel)

    def check_api_health(self):
        """Check API health status."""
        if self.console:
            self.console.print("\n[bold blue]🏥 API Health Check[/bold blue]")
            self.console.print("=" * 50)

        response = self.make_request("GET", "/health/detailed")

        if response:
            if self.console:
                self.console.print(f"[green]✓[/green] API Status: {response['status']}")
                self.console.print(f"[green]✓[/green] Service: {response['service']}")
                self.console.print(f"[green]✓[/green] Version: {response['version']}")

                if 'components' in response:
                    self.console.print("\n[bold]Components:[/bold]")
                    for component, status in response['components'].items():
                        status_icon = "[green]✓[/green]" if status['status'] == 'healthy' else "[red]✗[/red]"
                        self.console.print(f"{status_icon} {component}: {status['status']}")
        else:
            if self.console:
                self.console.print("[red]✗[/red] API health check failed")

    def show_main_menu(self):
        """Display main menu options."""
        if not self.console:
            print("SnapFlow CLI - Interactive Command Line Interface")
            print("=" * 60)

        while True:
            if self.console:
                # Check if we have a valid session
                is_logged_in = bool(self.config.token) and self.validate_session()
                
                # Show session status
                if is_logged_in:
                    session_info = f"[green]✓ Logged in[/green]"
                else:
                    session_info = "[red]✗ Not logged in[/red]"

                # Create main menu
                menu_table = Table(title=f"[bold blue]🚀 SnapFlow CLI Main Menu[/bold blue] {session_info}", show_header=False)
                menu_table.add_column("Option", style="cyan", width=30)
                menu_table.add_column("Description", style="white")

                menu_table.add_row("1", "🔐 Login / Register")
                menu_table.add_row("2", "⚙️  Configure API URL")
                menu_table.add_row("3", "🐳 Parse Docker Image")
                menu_table.add_row("4", "📋 List Docker Images")
                menu_table.add_row("5", "🏪 List Marketplace Products")
                menu_table.add_row("6", "🏥 Check API Health")

                if is_logged_in:
                    menu_table.add_row("7", "🚪 Logout")
                    menu_table.add_row("8", "❌ Exit")
                else:
                    menu_table.add_row("7", "❌ Exit")

                self.console.print(menu_table)

                choice = Prompt.ask("\nSelect an option", choices=["1", "2", "3", "4", "5", "6", "7", "8"], default="1")

                if choice == "1":
                    self.show_auth_menu()
                elif choice == "2":
                    self.set_api_url()
                elif choice == "3":
                    if self.validate_session():
                        self.parse_docker_image()
                    else:
                        self.console.print("[red]✗[/red] Please login first")
                elif choice == "4":
                    if self.validate_session():
                        self.list_docker_images()
                    else:
                        self.console.print("[red]✗[/red] Please login first")
                elif choice == "5":
                    if self.validate_session():
                        self.list_marketplace_products()
                    else:
                        self.console.print("[red]✗[/red] Please login first")
                elif choice == "6":
                    self.check_api_health()
                elif choice == "7":
                    if self.validate_session():
                        self.logout_user()
                    else:
                        self.console.print("[yellow]Goodbye! 👋[/yellow]")
                        break
                elif choice == "8":
                    if self.validate_session():
                        self.console.print("[yellow]Goodbye! 👋[/yellow]")
                        break
                    else:
                        self.console.print("[yellow]Goodbye! 👋[/yellow]")
                        break
            else:
                # Fallback to basic text menu
                print("\nMain Menu:")
                print("1. Login / Register")
                print("2. Configure API URL")
                print("3. Parse Docker Image")
                print("4. List Docker Images")
                print("5. List Marketplace Products")
                print("6. Check API Health")
                print("7. Exit")

                choice = input("\nSelect an option: ").strip()

                if choice == "1":
                    self.show_auth_menu()
                elif choice == "2":
                    self.set_api_url()
                elif choice == "3":
                    self.parse_docker_image()
                elif choice == "4":
                    self.list_docker_images()
                elif choice == "5":
                    self.list_marketplace_products()
                elif choice == "6":
                    self.check_api_health()
                elif choice == "7":
                    print("Goodbye!")
                    break

    def show_auth_menu(self):
        """Show authentication menu."""
        if self.console:
            auth_table = Table(title="[bold blue]🔐 Authentication Menu[/bold blue]", show_header=False)
            auth_table.add_column("Option", style="cyan", width=30)
            auth_table.add_column("Description", style="white")

            auth_table.add_row("1", "🔓 Login")
            auth_table.add_row("2", "📝 Register")
            auth_table.add_row("3", "🔙 Back to Main Menu")

            self.console.print(auth_table)

            choice = Prompt.ask("\nSelect an option", choices=["1", "2", "3"], default="1")

            if choice == "1":
                self.login_user()
            elif choice == "2":
                self.register_user()
            elif choice == "3":
                return
        else:
            print("\nAuthentication Menu:")
            print("1. Login")
            print("2. Register")
            print("3. Back to Main Menu")

            choice = input("\nSelect an option: ").strip()

            if choice == "1":
                self.login_user()
            elif choice == "2":
                self.register_user()
            elif choice == "3":
                return


def main():
    """Main entry point for the CLI."""
    cli = SnapFlowCLI()

    if cli.console:
        # Check session status
        is_logged_in = bool(cli.config.token) and cli.validate_session()
        
        # Create welcome message based on session status
        if is_logged_in:
            welcome_message = "[bold blue]Welcome back to SnapFlow CLI![/bold blue]\n\n"
            welcome_message += "[green]✓ You are logged in and your session is active[/green]\n\n"
            welcome_message += "Your interactive command-line interface for:\n"
            welcome_message += "• 🐳 Parsing Docker images with AI\n"
            welcome_message += "• 🔄 Converting to AMI formats\n"
            welcome_message += "• 🏪 Publishing to AWS Marketplace\n\n"
            welcome_message += "[yellow]Your session has been automatically restored![/yellow]"
            border_style = "green"
        else:
            welcome_message = "[bold blue]Welcome to SnapFlow CLI![/bold blue]\n\n"
            welcome_message += "[yellow]ℹ️ You are not logged in or your session has expired[/yellow]\n\n"
            welcome_message += "Your interactive command-line interface for:\n"
            welcome_message += "• 🐳 Parsing Docker images with AI\n"
            welcome_message += "• 🔄 Converting to AMI formats\n"
            welcome_message += "• 🏪 Publishing to AWS Marketplace\n\n"
            welcome_message += "Get started by logging in or registering!"
            border_style = "blue"
        
        welcome_panel = Panel(
            welcome_message,
            title="🚀 SnapFlow CLI",
            border_style=border_style
        )
        cli.console.print(welcome_panel)

    try:
        cli.show_main_menu()
    except KeyboardInterrupt:
        if cli.console:
            cli.console.print("\n[yellow]Goodbye! 👋[/yellow]")
        else:
            print("\nGoodbye!")
    except Exception as e:
        if cli.console:
            cli.console.print(f"\n[red]An error occurred: {e}[/red]")
        else:
            print(f"An error occurred: {e}")


if __name__ == "__main__":
    main()