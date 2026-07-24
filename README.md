# ⚡ AI Dev Agent

> **An Autonomous Software Engineering Platform & Executive Developer Workspace built with LangGraph, Streamlit, and Local LLMs.**

[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![LangGraph](https://img.shields.io/badge/Orchestration-LangGraph-orange.svg)](https://github.com/langchain-ai/langgraph)
[![Streamlit](https://img.shields.io/badge/UI-Streamlit-FF4B4B.svg)](https://streamlit.io/)
[![Docker](https://img.shields.io/badge/Sandbox-Docker-2496ED.svg)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**AI Dev Agent** transforms high-level natural language requirements into fully functional, tested, and validated software projects. Moving beyond basic snippet generation, it orchestrates the full software engineering lifecycle—including intelligent planning, dynamic execution routing, self-healing code repair, containerized sandboxing, and interactive web/CLI application hosting.

---

## 🌟 Key Highlights

- **🧠 LangGraph Workflow Orchestration**: Dynamic DAG state machine connecting multi-stage planning, intelligent routing, specialized execution nodes, and reflection-driven self-healing loops.
- **💾 Production-Grade Persistent Memory System**: SQLite-backed experience engine enforcing SOLID principles. Retains structured task records and repair experiences across sessions, retrieving past successes to enrich planning and error fix synthesis.
- **⏱️ Automated Checkpoint & Crash Recovery**: `CheckpointManager` captures state & workspace snapshots automatically at critical lifecycle stages (`PLANNING_COMPLETE`, `ROUTING_COMPLETE`, `CODE_GENERATED`, `EXECUTION_COMPLETE`, `FIX_SUCCESSFUL`, `FINAL_COMPLETION`), providing zero-data-loss crash recovery and step rollbacks.
- **🔀 Specialized Multi-Engine Architecture**: Dedicated execution pipelines optimized for Python CLI tools, compiled binaries (C, C++, Rust, Go, Java), and web services (FastAPI, Flask, Streamlit).
- **🛡️ Dual-Layer Execution Engine**: Host-level process isolation with strict allow-lists and cross-platform command normalization, plus full **Docker Sandbox** container isolation for zero-trust code execution.
- **🔄 Autonomous Self-Healing & Reflection**: Integrated AST & error stack-trace analysis (`ErrorAnalyzer`) with LLM-powered patch generation (`FixGenerator`) and automatic replanning escalation.
- **🎨 Executive Web Dashboard (`app.py`)**: Production-grade Streamlit suite featuring an Obsidian Glassmorphism UI, real-time DAG event streaming, 50+ prompt templates library, host toolkit matrix detection, interactive stdin console simulator, and live iFrame/API endpoint tester.
- **💻 Full-Featured CLI Mode (`main.py`)**: Command-line control with interactive prompts, proof-of-verification logging, ASCII tables, and quiet/verbose trace modes.

---

## 🏗️ System Architecture

```text
                                  ┌────────────────────────┐
                                  │    User Requirement    │
                                  │   (Web Dashboard/CLI)  │
                                  └───────────┬────────────┘
                                              │
                                              ▼
                                   ┌──────────────────────┐
                                   │     Planner Node     │
                                   └──────────┬───────────┘
                                              │
                                              ▼
                                   ┌──────────────────────┐
                                   │     Router Node      │
                                   └──────────┬───────────┘
                                              │
                    ┌─────────────────────────┼─────────────────────────┐
                    │                         │                         │
                    ▼                         ▼                         ▼
         ┌───────────────────┐     ┌───────────────────┐     ┌───────────────────┐
         │  Simple Executor  │     │ Compiled Executor │     │   Web Executor    │
         │  (Scripts / CLI)  │     │(C/C++/Rust/Go/Java│     │(FastAPI/Flask/etc)│
         └──────────┬────────┘     └──────────┬────────┘     └──────────┬────────┘
                    │                         │                         │
                    └─────────────────────────┼─────────────────────────┘
                                              │
                                              ▼
                                 ┌──────────────────────────┐
                                 │   Execution & Sandbox    │
                                 │ (Host / Docker Container)│
                                 └────────────┬─────────────┘
                                              │
                                   [ Error / Validation ]
                                              │
                                              ▼
                                 ┌──────────────────────────┐
                                 │ Self-Healing & Reflection│
                                 │(ErrorAnalyzer & FixGen)  │
                                 └────────────┬─────────────┘
                                              │
                                              ▼
                                 ┌──────────────────────────┐
                                 │   Live Output & Verification│
                                 │  (Interactive Lab / API) │
                                 └──────────────────────────┘
```

---

## 🧭 Dynamic Routing & Specialized Executors

| Executor | Target Technology & Languages | Key Capabilities |
| :--- | :--- | :--- |
| **`SimpleExecutor`** | Python scripts, CLI utilities, data processing scripts | Safe shell execution, process monitoring, output capture, process tree killing |
| **`CompiledExecutor`** | C, C++, Rust, Go, Java | Automated compiler detection, build system automation, compilation diagnostics analysis |
| **`WebExecutor`** | FastAPI, Flask, Streamlit web applications | Automated dependency resolution, background server spawning, health probes, OpenAPI validation |

---

## 💻 Executive Web Dashboard (`app.py`)

Run the Streamlit application to access the executive interface:

```bash
streamlit run app.py
```

### Dashboard Features:
1. **Studio Workspace**: Submit custom requirements or choose from **50+ prompt templates**. Monitor real-time step execution with live progress bars and streaming logs.
2. **LangGraph DAG Workflow**: Visualize the live state machine execution graph, active node states, and step-by-step trace history.
3. **Host Toolkit Detection**: View host system readiness for compilers (GCC, G++, Rust, Go, JDK), runtimes (Python, Node.js), and container engines (Docker).
4. **Interactive Program Simulator & Web Lab**:
   - **Console Simulator**: Run python scripts and compiled binaries with interactive `stdin` input support.
   - **Live Web Lab**: Embedded iFrame preview for HTML/web apps, automated FastAPI/Flask server manager, Swagger documentation viewer, and live API endpoint probe.

---

## 🚀 Quick Start Guide

### Prerequisites
- **Python**: `3.11` or higher
- **Ollama** (Local LLM Provider): Recommended model `gemma4:31b-cloud` (or `qwen2.5-coder`, `llama3`)
- *(Optional)* **Docker**: For running executions inside isolated sandbox containers

### 1. Installation & Setup

Clone the repository and install the dependencies:

```bash
# Clone repository
git clone https://github.com/Shubham260904/AI_Dev_Agent.git
cd AI_Dev_Agent

# Create & activate virtual environment
python -m venv .venv
# On Windows:
.venv\Scripts\activate
# On Linux/macOS:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Environment Configuration

Create a `.env` file in the root directory (or use defaults):

```env
OLLAMA_MODEL=gemma4:31b-cloud
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_TEMPERATURE=0
```

### 3. Launching the Agent

#### Web Dashboard Interface:
```bash
streamlit run app.py
```

#### Command-Line Interface (CLI):
```bash
# Interactive mode
python main.py

# Run a specific requirement
python main.py --requirement "Create a FastAPI weather service with GET /weather"

# Execute a pre-packaged example prompt
python main.py --example 1

# List all built-in examples
python main.py --list-examples

# Run with verbose trace output
python main.py --requirement "Write a C program for binary search" --verbose
```

---

## 📁 Repository Structure

```text
Ai_Dev_Agent/
├── app.py                     # Streamlit Executive Dashboard & Web Workspace
├── main.py                    # CLI Entry point with interactive & batch flags
├── requirements.txt           # Project dependencies
├── README.md                  # Project documentation
│
├── src/
│   ├── agent/
│   │   ├── config.py          # LLM initialization (LangChain Ollama wrapper)
│   │   ├── graph.py           # LangGraph DAG definition & conditional routing
│   │   ├── state.py           # Canonical AgentState schema
│   │   └── nodes/
│   │       ├── planner.py     # Task decomposition & project classification
│   │       ├── router.py      # Execution pathway router
│   │       ├── simple_executor.py   # Script & CLI executor
│   │       ├── compiled_executor.py # C/C++/Rust/Go/Java build executor
│   │       └── web_executor.py      # FastAPI/Flask server executor & probe
│   │
│   ├── checkpoint/            # Checkpoint & Crash Recovery System (SOLID Architecture)
│   │   ├── checkpoint_manager.py # Checkpoint facade, recovery & step rollback engine
│   │   ├── file_checkpoint_storage.py # Disk JSON storage implementation
│   │   ├── models.py          # CheckpointRecord & CheckpointStage schemas
│   │   └── storage_interface.py # Abstract Base Class for swappable storage backends
│   │
│   ├── memory/                # Persistent Memory System (SOLID Architecture)
│   │   ├── memory_manager.py  # Primary memory facade & prompt context builder
│   │   ├── models.py          # Structured Pydantic task & repair data models
│   │   ├── sqlite_storage.py  # SQLite cross-session storage & search engine
│   │   └── storage_interface.py # Abstract Base Class for swappable storage backends
│   │
│   ├── tools/
│   │   ├── code_generator.py  # LLM code synthesis engine
│   │   ├── docker_sandbox.py  # Containerized Docker execution sandbox
│   │   ├── error_analyzer.py  # Traceback & AST error diagnostic engine
│   │   ├── execution_manager.py # Host command runner with safety allow-list
│   │   ├── file_manager.py    # Workspace file I/O & project isolation
│   │   ├── fix_generator.py   # Self-healing code patch synthesis
│   │   ├── library_manager.py # Package dependency resolver & host scanner
│   │   └── project_manager.py # Project workspace management
│   │
│   └── utils/
│       └── json_parser.py     # Robust JSON extractor for LLM responses
│
├── tests/
│   ├── test_checkpoint.py     # Checkpoint & Recovery System test suite
│   └── test_memory.py         # Persistent Memory unit & integration test suite
│
├── mcp_servers/               # Model Context Protocol server implementations
│   ├── filesystem_mcp.py
│   └── terminal_mcp.py
│
└── generated_projects/        # Isolated output directory for created software
```

---

## 🔧 Technologies & Frameworks

- **Core Framework**: Python 3.11+
- **Agent Orchestration**: LangGraph, LangChain
- **LLM Runtime**: Ollama (`langchain-ollama`)
- **Web UI Engine**: Streamlit (Obsidian Glassmorphism Theme)
- **Validation & Data**: Pydantic v2
- **Persistence & Storage**: SQLite3, File Checkpoint Storage, Abstract Storage Interfaces (SOLID)
- **Supported Toolchains**: Python (Pip, Pytest), C/C++ (GCC/G++), Rust (`rustc`/`cargo`), Go, Java (JDK), Node.js
- **Web Frameworks**: FastAPI, Flask, Streamlit
- **Isolation & Safety**: Docker Engine API / CLI

---

## 🔮 Roadmap & Future Enhancements

- [x] LangGraph DAG workflow orchestration
- [x] Dynamic execution routing & specialized executors
- [x] Host environment toolkit detection & allow-list security
- [x] Streamlit web dashboard with interactive simulation & web lab
- [x] Error analysis & automated self-healing fix generator
- [x] Isolated Docker Sandbox execution backend
- [x] Persistent Memory System with cross-session retrieval & learning
- [x] Automated Checkpoint & Recovery System with step rollbacks
- [ ] Model Context Protocol (MCP) tool integration
- [ ] Multi-agent peer debate & architecture code reviews

---

## 👤 Author

**Shubham**
- **Role**: Custom Software Engineering Associate
- **GitHub**: [github.com/Shubham260904](https://github.com/Shubham260904)

---

## 📄 License

This project is open source and available for research, educational, and software engineering development purposes.