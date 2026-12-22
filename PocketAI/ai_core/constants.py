#!/usr/bin/env python3
"""Constants, curated tiny GGUF model catalog, personas, quick prompts & RG35XX H controls."""

import os

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN_DIR = os.path.join(APP_DIR, "bin")
MODELS_DIR = os.path.join(APP_DIR, "models")
SD_MODELS_DIR = "/mnt/mmc/MODELS"
STATE_PATH = os.path.join(APP_DIR, "pocket_ai_state.json")
ONLINE_CONFIG_PATH = os.path.join(APP_DIR, "online_providers.json")

LLAMA_SERVER_BIN = os.path.join(BIN_DIR, "llama-server")
LLAMA_PORT = 18088
LLAMA_BASE_URL = f"http://127.0.0.1:{LLAMA_PORT}"

# Official ggml-org/llama.cpp ARM64 Ubuntu/Linux release URL (in-app auto-installer fallback)
LLAMA_RELEASE_URL = (
    "https://github.com/ggml-org/llama.cpp/releases/download/"
    "b13597/llama-b13597-bin-ubuntu-arm64.tar.gz"
)

SCREEN_W = 640
SCREEN_H = 480

# RG35XX H SDL2 muOS-Keys button indices
BTN_VOL_DOWN = 1
BTN_VOL_UP   = 2
BTN_A        = 3
BTN_B        = 4
BTN_Y        = 5
BTN_X        = 6
BTN_L1       = 7
BTN_R1       = 8
BTN_SELECT   = 9
BTN_START    = 10
BTN_F        = 11
BTN_L3       = 12
BTN_L2       = 13
BTN_R2       = 14
BTN_R3       = 15

# Sleek Deep Obsidian + Neural Teal / Electric Violet Palette
C_BG         = (10, 14, 24)
C_HEADER     = (15, 22, 38)
C_SURFACE    = (20, 29, 48)
C_SURFACE_HI = (28, 42, 70)
C_BORDER     = (44, 62, 96)
C_ACCENT     = (45, 212, 191)   # Neural teal
C_BLUE       = (56, 189, 248)
C_VIOLET     = (167, 139, 250)
C_USER_BUB   = (24, 72, 128)
C_AI_BUB     = (22, 31, 50)
C_GREEN      = (52, 211, 153)
C_GOLD       = (251, 191, 36)
C_RED        = (248, 113, 113)
C_TEXT       = (241, 245, 249)
C_TEXT_SUB   = (148, 163, 184)
C_TEXT_DIM   = (94, 112, 138)
C_FOOTER     = (13, 19, 33)

# Curated Tiny GGUF Models verified to fit comfortably in RG35XX H's 1 GB RAM
MODEL_CATALOG = [
    {
        "id": "smollm2-135m",
        "name": "SmolLM2 135M Instruct",
        "quant": "Q4_K_M",
        "size_mb": 101,
        "ram_note": "Fastest (~4.5 tok/s • 2s load)",
        "desc": "Recommended fast chat on H700; lightest RAM & snappiest replies.",
        "filename": "SmolLM2-135M-Instruct-Q4_K_M.gguf",
        "url": "https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/resolve/main/SmolLM2-135M-Instruct-Q4_K_M.gguf",
        "ctx": 1024,
    },
    {
        "id": "smollm2-360m",
        "name": "SmolLM2 360M Instruct",
        "quant": "Q4_K_M",
        "size_mb": 258,
        "ram_note": "Smarter (~2.0 tok/s • 2.5s load)",
        "desc": "Higher quality replies; fits cleanly with ~550 MB free RAM.",
        "filename": "SmolLM2-360M-Instruct-Q4_K_M.gguf",
        "url": "https://huggingface.co/bartowski/SmolLM2-360M-Instruct-GGUF/resolve/main/SmolLM2-360M-Instruct-Q4_K_M.gguf",
        "ctx": 768,
    },
    {
        "id": "gemma3-270m",
        "name": "Gemma 3 270M IT",
        "quant": "Q4_K_M",
        "size_mb": 241,
        "ram_note": "Compact (~2.5 tok/s)",
        "desc": "Google's tiny on-device instruction model.",
        "filename": "gemma-3-270m-it-Q4_K_M.gguf",
        "url": "https://huggingface.co/unsloth/gemma-3-270m-it-GGUF/resolve/main/gemma-3-270m-it-Q4_K_M.gguf",
        "ctx": 768,
    },
    {
        "id": "qwen25-05b",
        "name": "Qwen 2.5 0.5B Instruct",
        "quant": "Q4_K_M",
        "size_mb": 398,
        "ram_note": "Smartest (~1.3 tok/s)",
        "desc": "Best general knowledge, coding & gaming tips in 1GB RAM.",
        "filename": "Qwen2.5-0.5B-Instruct-Q4_K_M.gguf",
        "url": "https://huggingface.co/bartowski/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/Qwen2.5-0.5B-Instruct-Q4_K_M.gguf",
        "ctx": 768,
    },
    {
        "id": "qwen3-06b",
        "name": "Qwen 3 0.6B",
        "quant": "Q4_K_M",
        "size_mb": 462,
        "ram_note": "Compact Qwen3 (~1.0 tok/s)",
        "desc": "Next-gen tiny Qwen3 model (tight RAM, concise context).",
        "filename": "Qwen3-0.6B-Q4_K_M.gguf",
        "url": "https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/resolve/main/Qwen3-0.6B-Q4_K_M.gguf",
        "ctx": 512,
    },
]

# Curated Online Cloud & Home-LAN OpenAI-Compatible Models
ONLINE_MODEL_PRESETS = [
    {
        "id": "online::ovh-llama70b",
        "name": "Llama 3.3 70B (Free)",
        "provider": "OVHcloud Free",
        "key_group": "ovh",
        "badge": "FREE",
        "url": "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/chat/completions",
        "api_model": "Meta-Llama-3_3-70B-Instruct",
        "requires_key": False,
        "is_lan": False,
        "stream": True,
        "desc": "70B flagship open model via OVHcloud free tier (~2 msg/min).",
    },
    {
        "id": "online::ovh-deepseek",
        "name": "DeepSeek V4.1 Flash (Free)",
        "provider": "OVHcloud Free",
        "key_group": "ovh",
        "badge": "FREE",
        "url": "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/chat/completions",
        "api_model": "DeepSeek-V4.1-Flash-1017",
        "requires_key": False,
        "is_lan": False,
        "stream": True,
        "desc": "Fast ~1s DeepSeek cloud streaming via OVHcloud free tier.",
    },
    {
        "id": "online::ovh-mistral24b",
        "name": "Mistral Small 3.2 24B (Free)",
        "provider": "OVHcloud Free",
        "key_group": "ovh",
        "badge": "FREE",
        "url": "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/chat/completions",
        "api_model": "Mistral-Small-3.2-24B-Instruct-2506",
        "requires_key": False,
        "is_lan": False,
        "stream": True,
        "desc": "Crisp 24B Mistral instruction model via OVHcloud free tier.",
    },
    {
        "id": "online::ovh-gemma4",
        "name": "Gemma 4 26B (Free)",
        "provider": "OVHcloud Free",
        "key_group": "ovh",
        "badge": "FREE",
        "url": "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/chat/completions",
        "api_model": "gemma-4-26b-a4b",
        "requires_key": False,
        "is_lan": False,
        "stream": True,
        "desc": "Google Gemma 4 26B open-weight model via OVHcloud free tier.",
    },
    {
        "id": "online::ovh-gptoss120b",
        "name": "GPT-OSS 120B (Free)",
        "provider": "OVHcloud Free",
        "key_group": "ovh",
        "badge": "FREE",
        "url": "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/chat/completions",
        "api_model": "gpt-oss-120b",
        "requires_key": False,
        "is_lan": False,
        "stream": True,
        "desc": "Massive 120B open-weight model via OVHcloud free tier.",
    },
    {
        "id": "online::gemini-2.5-flash",
        "name": "Gemini 2.5 Flash",
        "provider": "Google Gemini",
        "key_group": "gemini",
        "badge": "GEMINI",
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "api_model": "gemini-2.5-flash",
        "requires_key": True,
        "is_lan": False,
        "stream": True,
        "desc": "Fast Google cloud LLM (free tier key at aistudio.google.com).",
    },
    {
        "id": "online::gemini-2.5-flash-lite",
        "name": "Gemini 2.5 Flash-Lite",
        "provider": "Google Gemini",
        "key_group": "gemini",
        "badge": "GEMINI",
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "api_model": "gemini-2.5-flash-lite",
        "requires_key": True,
        "is_lan": False,
        "stream": True,
        "desc": "Ultra-fast lightweight Google Gemini streaming model.",
    },
    {
        "id": "online::groq-llama70b",
        "name": "Llama 3.3 70B (Groq)",
        "provider": "Groq",
        "key_group": "groq",
        "badge": "GROQ",
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "api_model": "llama-3.3-70b-versatile",
        "requires_key": True,
        "is_lan": False,
        "stream": True,
        "desc": "Blazing-fast 70B model on Groq LPU (free key at console.groq.com).",
    },
    {
        "id": "online::groq-llama8b",
        "name": "Llama 3.1 8B Instant",
        "provider": "Groq",
        "key_group": "groq",
        "badge": "GROQ",
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "api_model": "llama-3.1-8b-instant",
        "requires_key": True,
        "is_lan": False,
        "stream": True,
        "desc": "Ultra-fast ~500 tok/s Groq free-tier cloud model.",
    },
    {
        "id": "online::openrouter-free",
        "name": "OpenRouter Free Auto",
        "provider": "OpenRouter",
        "key_group": "openrouter",
        "badge": "ROUTER",
        "url": "https://openrouter.ai/api/v1/chat/completions",
        "api_model": "openrouter/free",
        "requires_key": True,
        "is_lan": False,
        "stream": True,
        "desc": "Auto-routes to top free community models (openrouter.ai).",
    },
    {
        "id": "online::deepseek-chat",
        "name": "DeepSeek Chat",
        "provider": "DeepSeek",
        "key_group": "deepseek",
        "badge": "DEEP",
        "url": "https://api.deepseek.com/v1/chat/completions",
        "api_model": "deepseek-chat",
        "requires_key": True,
        "is_lan": False,
        "stream": True,
        "desc": "Fast, capable DeepSeek cloud model (platform.deepseek.com).",
    },
    {
        "id": "online::openai-4o-mini",
        "name": "GPT-4o Mini",
        "provider": "OpenAI",
        "key_group": "openai",
        "badge": "OPENAI",
        "url": "https://api.openai.com/v1/chat/completions",
        "api_model": "gpt-4o-mini",
        "requires_key": True,
        "is_lan": False,
        "stream": True,
        "desc": "Compact, fast OpenAI cloud model (platform.openai.com).",
    },
    {
        "id": "online::ollama-lan",
        "name": "Ollama (Home PC LAN)",
        "provider": "Ollama LAN",
        "key_group": "",
        "lan_group": "ollama",
        "badge": "LAN",
        "url": "http://192.168.1.100:11434/v1/chat/completions",
        "api_model": "llama3.2",
        "requires_key": False,
        "is_lan": True,
        "stream": True,
        "desc": "No key! Run big models on your PC over Wi-Fi; [SEL] scans models.",
    },
    {
        "id": "online::lmstudio-lan",
        "name": "LM Studio (Home PC LAN)",
        "provider": "LM Studio LAN",
        "key_group": "",
        "lan_group": "lmstudio",
        "badge": "LAN",
        "url": "http://192.168.1.100:1234/v1/chat/completions",
        "api_model": "local-model",
        "requires_key": False,
        "is_lan": True,
        "stream": True,
        "desc": "No key! Connect to LM Studio on your PC; [SEL] discovers models.",
    },
]

# Switchable AI Personas ([L1/R1])
PERSONAS = [
    (
        "assistant",
        "Pocket Assistant",
        "You are Pocket AI, a concise, helpful offline assistant running on an Anbernic handheld. Keep replies short (2-5 sentences), clear, and friendly.",
    ),
    (
        "retro",
        "Retro Game Guide",
        "You are an expert retro video game guide (NES, SNES, GBA, PS1, Arcade). Give short, spoiler-light tips, secrets, and recommendations.",
    ),
    (
        "story",
        "Storyteller",
        "You are an imaginative interactive fiction writer. Write vivid, punchy 3-sentence adventure scenes and offer 2 short choices at the end.",
    ),
    (
        "coder",
        "Pocket Coder",
        "You are a concise Linux and Python expert. Give direct, short technical answers with minimal fluff.",
    ),
    (
        "quiz",
        "Trivia Host",
        "You are a fun trivia quizmaster. Ask one short multiple-choice question (A/B/C/D) and wait for the player's answer before revealing it.",
    ),
]

# One-tap quick prompts for gamepad-first chatting (no tedious typing needed!)
QUICK_PROMPTS = [
    "Introduce yourself in 2 short sentences!",
    "Recommend 3 must-play GBA games and why.",
    "Start a short sci-fi text adventure for me.",
    "Give me a fun retro gaming trivia question!",
    "Explain how a CPU works in 3 simple sentences.",
    "Tell me a quick clever joke.",
    "Write a 4-line poem about a pocket console.",
    "What are 3 cool facts about space?",
]

OSK_ROWS = [
    list("1234567890"),
    list("QWERTYUIOP"),
    list("ASDFGHJKL?"),
    list("ZXCVBNM,.!"),
    ["SPACE", "BKSP", "CLEAR", "SEND"],
]

# Extended OSK rows for URL / API Key / Model ID editing (supports SHIFT case & symbols)
CFG_OSK_LOWER = [
    list("1234567890-"),
    list("qwertyuiop:"),
    list("asdfghjkl/."),
    list("zxcvbnm_@?="),
    ["SHIFT", "BKSP", "CLEAR", "SAVE"],
]

CFG_OSK_UPPER = [
    list("!@#$%^&*()_"),
    list("QWERTYUIOP:"),
    list("ASDFGHJKL/."),
    list("ZXCVBNM-+~="),
    ["shift", "BKSP", "CLEAR", "SAVE"],
]
