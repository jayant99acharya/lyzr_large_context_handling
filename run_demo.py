#!/usr/bin/env python3
"""
Run script for the Large Context Handling Demo Application.

This script sets up the environment and starts the Flask demo application.
"""

import os
import sys
import subprocess
from pathlib import Path

def check_python_version():
    """Check if Python version is compatible."""
    if sys.version_info < (3, 8):
        print("Error: Python 3.8 or higher is required.")
        sys.exit(1)
    print(f"✓ Python {sys.version_info.major}.{sys.version_info.minor} detected")

def check_dependencies():
    """Check if required dependencies are installed."""
    # Map package names to their import names
    package_imports = {
        'flask': 'flask',
        'openai': 'openai',
        'anthropic': 'anthropic',
        'tiktoken': 'tiktoken',
        'numpy': 'numpy',
        'pandas': 'pandas',
        'scikit-learn': 'sklearn',
        'sentence-transformers': 'sentence_transformers',
        'chromadb': 'chromadb',
        'python-dotenv': 'dotenv'
    }
    
    missing_packages = []
    
    for package_name, import_name in package_imports.items():
        try:
            __import__(import_name)
            print(f"✓ {package_name}")
        except ImportError:
            missing_packages.append(package_name)
            print(f"✗ {package_name} (missing)")
    
    if missing_packages:
        print(f"\nMissing packages: {', '.join(missing_packages)}")
        print("Please install them using: pip install -r requirements.txt")
        return False
    
    return True

def setup_environment():
    """Set up the environment for the demo."""
    # Create necessary directories
    directories = ['data', 'logs']
    for directory in directories:
        Path(directory).mkdir(exist_ok=True)
        print(f"✓ Created directory: {directory}")
    
    # Check for .env file
    if not Path('.env').exists():
        if Path('.env.example').exists():
            print("⚠ No .env file found. Please copy .env.example to .env and configure your API keys.")
            print("  cp .env.example .env")
            print("  # Then edit .env with your API keys")
        else:
            print("⚠ No .env.example file found. Please create a .env file with your API keys.")
        return False
    else:
        print("✓ .env file found")
    
    return True

def run_tests():
    """Run the test suite."""
    print("\n🧪 Running tests...")
    try:
        result = subprocess.run([
            sys.executable, '-m', 'pytest', 'tests/', '-v'
        ], capture_output=True, text=True)
        
        if result.returncode == 0:
            print("✓ All tests passed!")
            return True
        else:
            print("✗ Some tests failed:")
            print(result.stdout)
            print(result.stderr)
            return False
    except FileNotFoundError:
        print("⚠ pytest not found. Skipping tests.")
        print("  Install pytest: pip install pytest")
        return True

def start_demo():
    """Start the demo application."""
    print("\n🚀 Starting the demo application...")
    print("📱 The demo will be available at: http://localhost:5000")
    print("🔧 Features available:")
    print("   • Single Agent Demo: http://localhost:5000/single-agent")
    print("   • Multi-Agent Demo: http://localhost:5000/multi-agent")
    print("   • API Documentation: Check the README.md")
    print("\n⚠ Note: You need valid API keys in your .env file for full functionality")
    print("💡 Tip: Try the demo scenarios for the best experience!")
    print("\n" + "="*60)
    
    # Change to demo directory and run the app
    os.chdir('demo')
    
    try:
        subprocess.run([sys.executable, 'app.py'])
    except KeyboardInterrupt:
        print("\n\n👋 Demo stopped. Thank you for trying the Large Context Handling System!")

def main():
    """Main function to run the demo setup and start."""
    print("🧠 Large Context Handling in Agentic Systems - Demo Setup")
    print("=" * 60)
    
    # Check Python version
    check_python_version()
    
    # Check dependencies
    print("\n📦 Checking dependencies...")
    if not check_dependencies():
        sys.exit(1)
    
    # Set up environment
    print("\n🔧 Setting up environment...")
    if not setup_environment():
        print("\n⚠ Environment setup incomplete. Please configure your .env file and try again.")
        sys.exit(1)
    
    # Ask if user wants to run tests
    print("\n" + "="*60)
    run_tests_choice = input("🧪 Run tests before starting demo? (y/N): ").lower().strip()
    
    if run_tests_choice in ['y', 'yes']:
        if not run_tests():
            continue_choice = input("\n⚠ Tests failed. Continue anyway? (y/N): ").lower().strip()
            if continue_choice not in ['y', 'yes']:
                sys.exit(1)
    
    # Start the demo
    print("\n" + "="*60)
    start_choice = input("🚀 Start the demo application? (Y/n): ").lower().strip()
    
    if start_choice not in ['n', 'no']:
        start_demo()
    else:
        print("👋 Demo setup complete. Run 'python demo/app.py' to start the application.")

if __name__ == "__main__":
    main()