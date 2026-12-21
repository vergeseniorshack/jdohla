# Contributing Guide

Thank you for your interest in contributing to **Card TCG IA**. To keep the architecture clean and symmetric across all three TCGs, please follow these guidelines before opening a Pull Request.

## 1. Environment Setup

```bash
git clone <repository-url>
cd card-tcg-ia
cp .env.example .env
docker compose up -d --build
