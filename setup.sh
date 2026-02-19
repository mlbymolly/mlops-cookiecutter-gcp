#!/bin/bash

# Ensure cookiecutter is installed
if ! command -v cookiecutter &> /dev/null
then
    echo "Cookiecutter not found. Installing..."
    pip install cookiecutter
fi

# Run the template from your GitHub repo
# Replace 'your-username/mlops-cursor-kit' with your actual repo path
echo "🚀 Initializing your MLOps Project with Cursor Intelligence..."
cookiecutter https://github.com/your-username/mlops-cursor-kit.git
