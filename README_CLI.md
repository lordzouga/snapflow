# SnapFlow CLI - Interactive Command Line Interface

An interactive Python CLI for the SnapFlow API that provides Docker image parsing, AMI conversion, and AWS Marketplace publishing capabilities.

## Features

- 🔐 **User Authentication**: Login, register, and session management
- 🐳 **Docker Image Parsing**: Parse Docker registry pages using AI
- 🔄 **AMI Conversion**: Convert Docker images to AMI format
- 🏪 **Marketplace Publishing**: Create and submit products to AWS Marketplace
- 📋 **Data Management**: View and manage your Docker images and products
- 🎨 **Beautiful Interface**: Rich, interactive terminal interface

## Installation

1. **Install dependencies**:
```bash
pip install -r requirements-cli.txt
```

2. **Make the CLI executable** (already done):
```bash
chmod +x snapflow_cli.py
```

3. **Run the CLI**:
```bash
python snapflow_cli.py
```

## Usage

### First Time Setup

1. Start the CLI:
```bash
python snapflow_cli.py
```

2. Configure API URL (default: `http://localhost:8000`):
   - Select option 2 from the main menu
   - Enter your SnapFlow API URL

3. Register or Login:
   - Select option 1 from the main menu
   - Choose to register a new account or login to existing one

### Main Workflow

1. **Parse Docker Image**:
   - Login to your account
   - Select option 3 from the main menu
   - Enter a Docker registry URL (e.g., `https://hub.docker.com/r/ubuntu/tags`)
   - Choose an LLM provider for parsing
   - View the parsed Docker image information

2. **Create AMI Conversion**:
   - After parsing a Docker image, you'll be prompted to create an AMI conversion
   - Select target AWS region and instance type
   - The conversion process will start automatically

3. **Create Marketplace Product**:
   - After successful AMI conversion, create a marketplace product
   - Enter product details (title, description, pricing model)
   - Choose pricing model (BYOL/FL)

4. **Submit to AWS Marketplace**:
   - Submit your product to AWS Marketplace for review
   - Track submission status through the CLI

### Menu Options

#### Main Menu
- **1** - 🔐 Login/Register: Authentication options
- **2** - ⚙️ Configure API URL: Set API endpoint
- **3** - 🐳 Parse Docker Image: Parse Docker registry pages
- **4** - 📋 List Docker Images: View your parsed images
- **5** - 🏪 List Marketplace Products: View your products
- **6** - 🏥 Check API Health: Verify API connectivity
- **7** - 🚪 Logout: End current session
- **8** - ❌ Exit: Close the CLI

#### Authentication Menu
- **1** - 🔓 Login: Sign in to existing account
- **2** - 📝 Register: Create new account
- **3** - 🔙 Back: Return to main menu

## API Endpoints Used

The CLI interacts with the following SnapFlow API endpoints:

### Authentication
- `POST /api/v1/auth/login` - User login
- `POST /api/v1/auth/register` - User registration
- `POST /api/v1/auth/refresh` - Token refresh
- `POST /api/v1/auth/logout` - User logout

### Docker Images
- `POST /api/v1/docker/parse` - Parse Docker registry page
- `GET /api/v1/docker/` - List Docker images
- `GET /api/v1/docker/{id}` - Get Docker image details
- `GET /api/v1/docker/llm-providers` - Get LLM providers

### AMI Conversions
- `POST /api/v1/conversions` - Create AMI conversion
- `GET /api/v1/conversions/` - List conversions
- `GET /api/v1/conversions/{id}` - Get conversion details

### Marketplace
- `POST /api/v1/marketplace/products` - Create product
- `GET /api/v1/marketplace/products` - List products
- `GET /api/v1/marketplace/products/{id}` - Get product details
- `POST /api/v1/marketplace/products/{id}/submit` - Submit product

### Health
- `GET /health` - Basic health check
- `GET /health/detailed` - Detailed health status

## Session Management

The CLI automatically saves your session to `~/.snapflow_session.json`:
- Authentication tokens are persisted between sessions
- API URL configuration is saved
- Session data is encrypted for security

## Configuration

### Environment Variables
You can configure the CLI using environment variables:

```bash
export SNAPFLOW_API_URL="http://localhost:8000"
export SNAPFLOW_LOG_LEVEL="INFO"
```

### Session File Location
Default: `~/.snapflow_session.json`

You can override this by setting:
```bash
export SNAPFLOW_SESSION_FILE="/path/to/session.json"
```

## Error Handling

The CLI includes comprehensive error handling:
- **Connection Errors**: Graceful handling of API connectivity issues
- **Authentication Errors**: Automatic token refresh and re-authentication prompts
- **Validation Errors**: Clear error messages for invalid inputs
- **Network Timeouts**: Retry logic for temporary network issues

## Examples

### Parse a Docker Image
```
Select an option: 3
Docker registry URL [https://hub.docker.com/r/ubuntu/tags]: https://hub.docker.com/r/nginx/tags
Choose LLM provider [openrouter]: openrouter
```

### Create AMI Conversion
```
Target AWS region [us-east-1]: us-west-2
Instance type for conversion [t2.micro]: t3.small
```

### Create Marketplace Product
```
Product title: Nginx Web Server
Short description: High-performance web server
Pricing model [BYOL]: BYOL
```

## Troubleshooting

### Common Issues

1. **Cannot connect to API**:
   - Ensure the SnapFlow API server is running
   - Check the API URL configuration
   - Verify network connectivity

2. **Authentication failed**:
   - Verify your credentials
   - Check if your account is verified
   - Try registering a new account

3. **Docker parsing failed**:
   - Ensure the registry URL is valid
   - Check if LLM provider is configured
   - Verify the URL is accessible

4. **Session expired**:
   - The CLI will automatically refresh tokens
   - If refresh fails, you'll be prompted to login again

### Debug Mode

Enable debug logging by setting:
```bash
export SNAPFLOW_DEBUG=1
```

## Development

### Running Tests
```bash
python -m pytest tests/
```

### Code Formatting
```bash
black snapflow_cli.py
```

### Linting
```bash
flake8 snapflow_cli.py
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## License

This CLI is part of the SnapFlow project. See the main project license for details.

## Support

For issues and questions:
- Create an issue in the repository
- Check the troubleshooting section
- Review the API documentation