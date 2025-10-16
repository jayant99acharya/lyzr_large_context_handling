# Deployment Guide - Large Context Handling System

## Quick Start

### 1. Prerequisites
- Python 3.8 or higher
- Git
- API keys for OpenAI and/or Anthropic

### 2. Installation

```bash
# Clone the repository
git clone <repository-url>
cd large_context_handling

# Install dependencies
pip install -r requirements.txt

# Set up environment
cp .env.example .env
# Edit .env with your API keys
```

### 3. Configuration

Edit the `.env` file with your API keys:

```bash
# API Keys
OPENAI_API_KEY=your_openai_api_key_here
ANTHROPIC_API_KEY=your_anthropic_api_key_here

# Model Configuration
DEFAULT_MODEL=gpt-4
MAX_CONTEXT_TOKENS=8000
COMPRESSION_RATIO=0.3
```

### 4. Run the Demo

```bash
# Quick start
python run_demo.py

# Or run directly
cd demo
python app.py
```

The demo will be available at: http://localhost:5000

## Production Deployment

### Docker Deployment

1. **Create Dockerfile:**

```dockerfile
FROM python:3.9-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 5000

CMD ["python", "demo/app.py"]
```

2. **Build and run:**

```bash
docker build -t large-context-ai .
docker run -p 5000:5000 --env-file .env large-context-ai
```

### Cloud Deployment Options

#### 1. Heroku

```bash
# Install Heroku CLI
# Create Procfile
echo "web: python demo/app.py" > Procfile

# Deploy
heroku create your-app-name
heroku config:set OPENAI_API_KEY=your_key
heroku config:set ANTHROPIC_API_KEY=your_key
git push heroku main
```

#### 2. AWS EC2

```bash
# Launch EC2 instance
# Install dependencies
sudo yum update -y
sudo yum install python3 python3-pip git -y

# Clone and setup
git clone <repository-url>
cd large_context_handling
pip3 install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your keys

# Run with gunicorn
pip3 install gunicorn
gunicorn --bind 0.0.0.0:5000 demo.app:app
```

#### 3. Google Cloud Run

```yaml
# cloudbuild.yaml
steps:
- name: 'gcr.io/cloud-builders/docker'
  args: ['build', '-t', 'gcr.io/$PROJECT_ID/large-context-ai', '.']
- name: 'gcr.io/cloud-builders/docker'
  args: ['push', 'gcr.io/$PROJECT_ID/large-context-ai']
```

```bash
gcloud builds submit --config cloudbuild.yaml
gcloud run deploy --image gcr.io/$PROJECT_ID/large-context-ai
```

## Performance Optimization

### 1. Database Optimization

```python
# Use PostgreSQL for production
pip install psycopg2-binary

# Update memory_system.py to use PostgreSQL
DATABASE_URL = "postgresql://user:password@localhost/dbname"
```

### 2. Caching

```python
# Add Redis caching
pip install redis

# Cache embeddings and context
import redis
cache = redis.Redis(host='localhost', port=6379, db=0)
```

### 3. Load Balancing

```nginx
# nginx.conf
upstream app_servers {
    server 127.0.0.1:5000;
    server 127.0.0.1:5001;
    server 127.0.0.1:5002;
}

server {
    listen 80;
    location / {
        proxy_pass http://app_servers;
    }
}
```

## Monitoring and Logging

### 1. Application Monitoring

```python
# Add to demo/app.py
import logging
from flask import request
import time

@app.before_request
def log_request_info():
    app.logger.info('Request: %s %s', request.method, request.url)

@app.after_request
def log_response_info(response):
    app.logger.info('Response: %s', response.status_code)
    return response
```

### 2. Performance Metrics

```python
# Add Prometheus metrics
from prometheus_client import Counter, Histogram, generate_latest

REQUEST_COUNT = Counter('requests_total', 'Total requests')
REQUEST_LATENCY = Histogram('request_duration_seconds', 'Request latency')

@app.route('/metrics')
def metrics():
    return generate_latest()
```

### 3. Health Checks

```python
@app.route('/health')
def health_check():
    return {
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'version': '1.0.0'
    }
```

## Security Considerations

### 1. API Key Security

```python
# Use environment variables
import os
from cryptography.fernet import Fernet

# Encrypt API keys
def encrypt_api_key(key):
    f = Fernet(os.environ['ENCRYPTION_KEY'])
    return f.encrypt(key.encode())
```

### 2. Rate Limiting

```python
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

limiter = Limiter(
    app,
    key_func=get_remote_address,
    default_limits=["100 per hour"]
)

@app.route('/api/chat')
@limiter.limit("10 per minute")
def chat():
    # Your chat logic
    pass
```

### 3. Input Validation

```python
from marshmallow import Schema, fields, validate

class ChatRequestSchema(Schema):
    message = fields.Str(required=True, validate=validate.Length(min=1, max=10000))
    collaborative = fields.Bool(missing=False)
```

## Scaling Strategies

### 1. Horizontal Scaling

- Deploy multiple instances behind a load balancer
- Use shared database for session storage
- Implement sticky sessions for WebSocket connections

### 2. Vertical Scaling

- Increase memory for larger context windows
- Use faster CPUs for embedding computations
- Add GPU support for transformer models

### 3. Database Scaling

- Use read replicas for memory system
- Implement database sharding by user/session
- Cache frequently accessed contexts

## Troubleshooting

### Common Issues

1. **Memory Errors**
   ```bash
   # Increase memory limits
   export PYTHONHASHSEED=0
   ulimit -v 8000000  # 8GB virtual memory
   ```

2. **API Rate Limits**
   ```python
   # Implement exponential backoff
   import time
   import random
   
   def retry_with_backoff(func, max_retries=3):
       for i in range(max_retries):
           try:
               return func()
           except RateLimitError:
               time.sleep(2 ** i + random.uniform(0, 1))
   ```

3. **Database Connection Issues**
   ```python
   # Use connection pooling
   from sqlalchemy import create_engine
   from sqlalchemy.pool import QueuePool
   
   engine = create_engine(
       DATABASE_URL,
       poolclass=QueuePool,
       pool_size=10,
       max_overflow=20
   )
   ```

### Debugging

```python
# Enable debug logging
import logging
logging.basicConfig(level=logging.DEBUG)

# Add request tracing
@app.before_request
def trace_request():
    request.start_time = time.time()

@app.after_request
def trace_response(response):
    duration = time.time() - request.start_time
    app.logger.info(f"Request took {duration:.2f}s")
    return response
```

## Maintenance

### 1. Regular Updates

```bash
# Update dependencies
pip list --outdated
pip install --upgrade package_name

# Update models
# Check for new embedding models
# Update tokenizer versions
```

### 2. Database Maintenance

```python
# Clean old memories
def cleanup_old_memories():
    cutoff_date = datetime.now() - timedelta(days=30)
    memory_system.cleanup_old_memories(max_age_days=30)

# Optimize database
def optimize_database():
    # Run VACUUM on SQLite
    # Reindex ChromaDB collections
    pass
```

### 3. Monitoring

```python
# Set up alerts
def check_system_health():
    metrics = {
        'memory_usage': get_memory_usage(),
        'response_time': get_avg_response_time(),
        'error_rate': get_error_rate()
    }
    
    if metrics['error_rate'] > 0.05:  # 5% error rate
        send_alert("High error rate detected")
```

## Support

For issues and questions:
- Check the troubleshooting section above
- Review the logs in `./logs/system.log`
- Open an issue in the repository
- Contact the development team

## License

This project is licensed under the MIT License - see the LICENSE file for details.