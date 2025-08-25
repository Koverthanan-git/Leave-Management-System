# Leave Management System with MCP Auth and Google OAuth

This is an enhanced version of the Leave Management System that integrates with MongoDB for data storage and Google OAuth for authentication. The system uses MCP (Model-Controller-Presenter) architecture with FastAPI.

## Features

- **Google OAuth Authentication**: Secure login using Google accounts
- **Role-Based Access Control**: Different permissions for employees and HR
- **MongoDB Integration**: Persistent data storage
- **RESTful API**: Built with FastAPI
- **MCP Architecture**: Clean separation of concerns

## Prerequisites

- Python 3.8+
- MongoDB (local or cloud instance)
- Google OAuth 2.0 credentials

## Setup

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd MCP_Authentication
   ```

2. **Create and activate virtual environment**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: .\\venv\\Scripts\\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables**
   - Copy `.env.example` to `.env`
   - Update the values in `.env` with your configuration
   ```bash
   cp .env.example .env
   ```

5. **Google OAuth Setup**
   - Go to [Google Cloud Console](https://console.cloud.google.com/)
   - Create a new project or select an existing one
   - Enable the Google+ API
   - Create OAuth 2.0 credentials (Web application)
   - Add authorized redirect URIs:
     - `http://localhost:8000/auth/google/callback`
   - Copy the Client ID and Client Secret to your `.env` file

## Running the Application

1. **Start MongoDB**
   Make sure MongoDB is running locally or update the `MONGODB_URI` in `.env`

2. **Run the server**
   ```bash
   uvicorn mcp_server_oauth:app --reload
   ```

3. **Access the API**
   - API documentation: http://localhost:8000/docs
   - MCP endpoint: http://localhost:8000/mcp

## API Endpoints

### Authentication
- `GET /auth/google` - Initiate Google OAuth flow
- `GET /auth/google/callback` - OAuth callback (handled automatically)

### MCP Tools
All MCP tools are available at `/mcp` and require authentication.

#### Employee Endpoints
- `get_my_leave_balance` - View your leave balance
- `apply_leave` - Submit a leave request

#### HR Endpoints
- `hr_view_employee_leave` - View any employee's leave details
- `hr_approve_leave` - Approve or reject leave requests

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `MONGODB_URI` | MongoDB connection string | `mongodb://localhost:27017/` |
| `MONGODB_DB_NAME` | Database name | `leave_management` |
| `SECRET_KEY` | JWT secret key | - |
| `ALGORITHM` | JWT algorithm | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token expiration time | `30` |
| `GOOGLE_CLIENT_ID` | Google OAuth client ID | - |
| `GOOGLE_CLIENT_SECRET` | Google OAuth client secret | - |
| `GOOGLE_REDIRECT_URI` | OAuth callback URL | `http://localhost:8000/auth/google/callback` |

## Testing

1. **Run tests**
   ```bash
   python -m pytest
   ```

## Deployment

For production deployment, consider:
- Using a production-grade ASGI server like Gunicorn with Uvicorn workers
- Setting up HTTPS with a reverse proxy (Nginx, Traefik)
- Using environment variables for sensitive configuration
- Implementing proper logging and monitoring

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
