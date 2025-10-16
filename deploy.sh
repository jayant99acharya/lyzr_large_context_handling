#!/bin/bash

# Large Context Handling System - Quick Deploy Script
# This script helps you deploy the application to various hosting platforms

echo "🚀 Large Context Handling System - Deployment Script"
echo "=================================================="

# Check if git is initialized
if [ ! -d ".git" ]; then
    echo "📝 Initializing git repository..."
    git init
    git add .
    git commit -m "Initial commit - Large Context Handling System"
fi

echo ""
echo "Select your deployment platform:"
echo "1) Heroku (Recommended)"
echo "2) Railway"
echo "3) Render"
echo "4) Vercel"
echo "5) Manual setup instructions"
echo ""

read -p "Enter your choice (1-5): " choice

case $choice in
    1)
        echo ""
        echo "🔧 Deploying to Heroku..."
        echo "========================="
        
        # Check if Heroku CLI is installed
        if ! command -v heroku &> /dev/null; then
            echo "❌ Heroku CLI not found. Please install it first:"
            echo "   https://devcenter.heroku.com/articles/heroku-cli"
            exit 1
        fi
        
        # Login to Heroku
        echo "🔐 Please login to Heroku..."
        heroku login
        
        # Create app name
        APP_NAME="large-context-demo-$(date +%s)"
        echo "📱 Creating Heroku app: $APP_NAME"
        heroku create $APP_NAME
        
        # Set environment variables
        echo "🔑 Setting up environment variables..."
        echo "Please enter your OpenAI API key (or press Enter to skip):"
        read -s OPENAI_KEY
        if [ ! -z "$OPENAI_KEY" ]; then
            heroku config:set OPENAI_API_KEY=$OPENAI_KEY --app $APP_NAME
        fi
        
        echo "Please enter your Anthropic API key (or press Enter to skip):"
        read -s ANTHROPIC_KEY
        if [ ! -z "$ANTHROPIC_KEY" ]; then
            heroku config:set ANTHROPIC_API_KEY=$ANTHROPIC_KEY --app $APP_NAME
        fi
        
        heroku config:set FLASK_ENV=production --app $APP_NAME
        heroku config:set FLASK_DEBUG=false --app $APP_NAME
        
        # Deploy
        echo "🚀 Deploying to Heroku..."
        git add .
        git commit -m "Deploy to Heroku" || true
        git push heroku main
        
        echo ""
        echo "✅ Deployment complete!"
        echo "🌐 Your app is available at: https://$APP_NAME.herokuapp.com"
        echo "📱 Single Agent Demo: https://$APP_NAME.herokuapp.com/single-agent"
        echo "👥 Multi-Agent Demo: https://$APP_NAME.herokuapp.com/multi-agent"
        echo ""
        echo "🎯 For Hackathon Submission:"
        echo "Frontend Project URL: https://$APP_NAME.herokuapp.com"
        ;;
        
    2)
        echo ""
        echo "🔧 Deploying to Railway..."
        echo "========================="
        
        if ! command -v railway &> /dev/null; then
            echo "❌ Railway CLI not found. Installing..."
            npm install -g @railway/cli
        fi
        
        echo "🔐 Please login to Railway..."
        railway login
        
        echo "🚀 Deploying to Railway..."
        railway init
        railway up
        
        echo ""
        echo "✅ Deployment complete!"
        echo "🌐 Check your Railway dashboard for the app URL"
        ;;
        
    3)
        echo ""
        echo "🔧 Render Deployment Instructions"
        echo "================================="
        echo ""
        echo "1. Go to https://render.com and sign up/login"
        echo "2. Click 'New +' and select 'Web Service'"
        echo "3. Connect your GitHub repository"
        echo "4. Configure the service:"
        echo "   - Name: large-context-handling"
        echo "   - Environment: Python 3"
        echo "   - Build Command: pip install -r requirements.txt"
        echo "   - Start Command: python demo/app.py"
        echo "5. Add environment variables:"
        echo "   - OPENAI_API_KEY: your_openai_key"
        echo "   - ANTHROPIC_API_KEY: your_anthropic_key"
        echo "   - FLASK_ENV: production"
        echo "6. Click 'Create Web Service'"
        echo ""
        echo "Your app will be available at: https://your-app-name.onrender.com"
        ;;
        
    4)
        echo ""
        echo "🔧 Vercel Deployment Instructions"
        echo "================================="
        echo ""
        if ! command -v vercel &> /dev/null; then
            echo "❌ Vercel CLI not found. Installing..."
            npm install -g vercel
        fi
        
        echo "🔐 Please login to Vercel..."
        vercel login
        
        echo "🚀 Deploying to Vercel..."
        vercel
        
        echo ""
        echo "✅ Deployment complete!"
        echo "🌐 Check your Vercel dashboard for the app URL"
        ;;
        
    5)
        echo ""
        echo "📋 Manual Deployment Instructions"
        echo "================================="
        echo ""
        echo "Required files for deployment:"
        echo "✅ Procfile - Heroku process definition"
        echo "✅ runtime.txt - Python version specification"
        echo "✅ requirements.txt - Python dependencies"
        echo "✅ demo/app.py - Production-ready Flask app"
        echo ""
        echo "Environment variables needed:"
        echo "- OPENAI_API_KEY (required)"
        echo "- ANTHROPIC_API_KEY (optional)"
        echo "- FLASK_ENV=production"
        echo "- PORT (auto-set by most platforms)"
        echo ""
        echo "Deployment commands:"
        echo "1. git init && git add . && git commit -m 'Initial commit'"
        echo "2. Follow your platform's deployment guide"
        echo "3. Set environment variables in platform dashboard"
        echo "4. Deploy and test!"
        ;;
        
    *)
        echo "❌ Invalid choice. Please run the script again."
        exit 1
        ;;
esac

echo ""
echo "🎉 Deployment process completed!"
echo ""
echo "📝 Next steps:"
echo "1. Test your deployed application"
echo "2. Verify all features work correctly"
echo "3. Add the URL to your hackathon submission"
echo ""
echo "🏆 For Lyzr Hackathon 2025 submission:"
echo "Use your deployed URL as the 'Frontend Project URL'"
echo ""
echo "Good luck with your submission! 🚀"