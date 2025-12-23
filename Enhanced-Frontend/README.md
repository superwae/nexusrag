# YOUMNA AI - Intelligent Document Assistant

A full-stack AI-powered document assistant that combines RAG (Retrieval-Augmented Generation) with an intuitive web interface for intelligent document search and analysis.

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────┐
│              YOUMNA AI Platform                     │
├─────────────────────────────────────────────────────┤
│                                                     │
│  ┌──────────────┐           ┌──────────────┐      │
│  │  Frontend    │  ◄──────► │  Backend     │      │
│  │  (Next.js)   │    API    │  (Flask)     │      │
│  │              │           │              │      │
│  │  - Chat UI   │           │  - RAG       │      │
│  │  - Upload    │           │  - Vector DB │      │
│  │  - Search    │           │  - LLM       │      │
│  └──────────────┘           └──────────────┘      │
│                                                     │
└─────────────────────────────────────────────────────┘
```

## 📁 Repository Structure

```
Enhanced-Frontend/
├── azure-pipelines.yml          # Frontend CI/CD pipeline
├── .gitignore                   # Root gitignore
├── README.md                    # This file
│
└── YoumnaCore/                  # Frontend Application
    ├── src/
    │   ├── app/                 # Next.js pages
    │   ├── components/          # React components
    │   ├── services/            # API services
    │   └── config/              # Configuration
    ├── public/                  # Static assets
    ├── package.json
    ├── next.config.js
    ├── tailwind.config.js
    └── README.md

Note: Backend (rag-project) is deployed separately.
```

## 🚀 Quick Start

### Prerequisites

- **Node.js 18+** (for frontend)
- **Backend API** running at the configured URL (deployed separately)

### Local Development

#### Start Frontend (Next.js)

```bash
cd YoumnaCore

# Install dependencies
npm install

# Start development server
npm run dev
```

Frontend runs at: **http://localhost:3000**

**Note:** Ensure your backend API URL is correctly configured in:

- `YoumnaCore/src/config/api.ts` (for development)
- Set `NEXT_PUBLIC_API_BASE_URL` environment variable (for build)

### Building for Production

```bash
cd YoumnaCore

# Install dependencies
npm install

# Set backend URL (optional, defaults to production URL)
export NEXT_PUBLIC_API_BASE_URL=https://your-backend-url.com

# Build static export
npm run build

# Output will be in the 'out' directory
```

## 🎯 Features

### Frontend (Next.js)

- **Interactive Chat Interface** - Ask questions and get AI-powered answers
- **Document Upload** - Upload PDFs, DOCX, TXT, JSON, CSV, SQL files
- **Smart Search** - Search through indexed documents
- **Database Management** - Switch between Pinecone, Qdrant, Azure vector databases
- **Knowledge Base** - Browse all indexed documents
- **Dashboard** - View analytics and system statistics

### Backend (Flask - Deployed Separately)

- **RAG Pipeline** - Retrieval-Augmented Generation for accurate responses
- **Multiple Vector Databases** - Support for Pinecone, Qdrant, Azure
- **Document Processing** - Extract and chunk various file formats
- **LLM Integration** - OpenAI GPT integration
- **Health Monitoring** - Health check endpoints
- **Deployed at:** https://rag-app.orangefield-7fcf7876.uaenorth.azurecontainerapps.io

## 🔧 Technology Stack

### Frontend

- **Framework**: Next.js 14 (React)
- **UI**: Tailwind CSS, Radix UI
- **State Management**: React Hooks
- **Deployment**: Azure Static Web Storage

### Backend

- **Framework**: Flask (Python)
- **Vector Databases**: Pinecone, Qdrant, Azure Cognitive Search
- **LLM**: OpenAI GPT-4
- **Containerization**: Docker
- **Deployment**: Azure Container Apps

## 📦 Deployment

This project uses Azure DevOps pipeline for automatic frontend deployment.

### Deployment Pipeline

The pipeline automatically deploys the frontend when code is pushed to the `main` branch.

**Pipeline Stages:**

1. **Build Frontend** - Build Next.js static export
2. **Deploy Frontend** - Deploy to Azure Storage CDN
3. **Integration Tests** - Run smoke tests

### Quick Deploy

```bash
# Commit your changes
git add .
git commit -m "Your changes"

# Push to main branch (triggers automatic deployment)
git push origin main
```

**Azure Pipeline Configuration:**

- Pipeline file: [azure-pipelines.yml](./azure-pipelines.yml)
- Builds and deploys frontend automatically on push to main branch

## 🌐 Deployed URLs

- **Frontend**: https://youmna-frontend.azurewebsites.net
- **Backend**: https://rag-app.orangefield-7fcf7876.uaenorth.azurecontainerapps.io

## 🔐 Environment Variables

### Backend (.env in rag-project/)

```env
OPENAI_API_KEY=your_openai_key
PINECONE_API_KEY=your_pinecone_key
QDRANT_URL=your_qdrant_url
AZURE_SEARCH_KEY=your_azure_key
```

### Frontend (build-time)

```env
NEXT_PUBLIC_API_BASE_URL=https://your-backend-url.com
```

## 🧪 Testing

### Backend Tests

```bash
cd rag-project
python -m pytest tests/
```

### Frontend Tests

```bash
cd YoumnaCore
npm run test  # If tests are configured
```

### Integration Tests

```bash
# Test backend health
curl http://localhost:5000/health

# Test frontend
curl http://localhost:3000
```

## 📚 Documentation

- [Frontend Documentation](./YoumnaCore/README.md)
- [Frontend Setup Guide](./YoumnaCore/SETUP_GUIDE.md)
- [API Status Monitoring](./YoumnaCore/API_STATUS_MONITORING.md)
- [Architecture Documentation](./YoumnaCore/ARCHITECTURE.md)
- [Azure Pipeline](./azure-pipelines.yml)

## 🤝 Contributing

1. Create a feature branch

   ```bash
   git checkout -b feature/your-feature-name
   ```

2. Make your changes and commit

   ```bash
   git add .
   git commit -m "Add your feature"
   ```

3. Push to your branch

   ```bash
   git push origin feature/your-feature-name
   ```

4. Create a Pull Request
   - PR triggers pipeline validation
   - Review and merge when checks pass

## 🔍 Troubleshooting

### Frontend Issues

- **Can't connect to backend**: Verify backend URL in `YoumnaCore/src/config/api.ts`
- **Build fails**: Check Node.js version (requires 18+)
- **Port 3000 in use**: Run `lsof -ti:3000 | xargs kill -9`

### Backend Issues

- **Import errors**: Activate virtual environment
- **Database connection**: Check environment variables
- **Port 5000 in use**: Run `lsof -ti:5000 | xargs kill -9`

### Deployment Issues

- **Pipeline fails at build stage**: Check Node.js version in pipeline (requires 20.x)
- **Azure Storage upload fails**: Verify Azure service connection and storage account permissions
- **Backend connection fails**: Verify backend URL is correct in pipeline variables

## 📊 Project Status

- ✅ Frontend: Deployed and running at Azure Storage Static Website
- ✅ Backend: Deployed and running separately at Azure Container Apps
- ✅ Frontend CI/CD Pipeline: Configured and automated
- ✅ Documentation: Updated for frontend-only repository

## 📝 License

[Add your license here]

## 👥 Team

[Add team information here]

## 📧 Support

For issues or questions:

1. Check documentation in this repository
2. Review Azure DevOps pipeline logs at your Azure DevOps project
3. Verify backend API is running at: https://rag-app.orangefield-7fcf7876.uaenorth.azurecontainerapps.io/health
4. Contact the development team

---

**Built with ❤️ by the YOUMNA AI Team**
