"""
Setup script for Large Context Handling System.
"""

from setuptools import setup, find_packages
import os

# Read the contents of README file
this_directory = os.path.abspath(os.path.dirname(__file__))
with open(os.path.join(this_directory, 'README.md'), encoding='utf-8') as f:
    long_description = f.read()

# Read requirements
with open('requirements.txt') as f:
    requirements = f.read().splitlines()

setup(
    name="large-context-handling",
    version="1.0.0",
    author="Lyzr Hackathon 2025",
    author_email="contact@example.com",
    description="A comprehensive multi-turn agent system with advanced large context handling capabilities",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/your-username/large-context-handling",
    packages=find_packages(),
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Topic :: Scientific/Engineering :: Artificial Intelligence",
        "Topic :: Software Development :: Libraries :: Python Modules",
    ],
    python_requires=">=3.8",
    install_requires=requirements,
    extras_require={
        "dev": [
            "pytest>=7.0.0",
            "pytest-asyncio>=0.21.0",
            "pytest-cov>=4.0.0",
            "black>=23.0.0",
            "flake8>=6.0.0",
            "mypy>=1.0.0",
        ],
        "docs": [
            "sphinx>=5.0.0",
            "sphinx-rtd-theme>=1.0.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "large-context-demo=run_demo:main",
        ],
    },
    include_package_data=True,
    package_data={
        "demo": ["templates/*.html", "static/*"],
    },
    keywords="ai, agents, context-management, llm, multi-agent, nlp",
    project_urls={
        "Bug Reports": "https://github.com/your-username/large-context-handling/issues",
        "Source": "https://github.com/your-username/large-context-handling",
        "Documentation": "https://github.com/your-username/large-context-handling/blob/main/README.md",
    },
)