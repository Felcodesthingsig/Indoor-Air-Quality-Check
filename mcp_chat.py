import asyncio
import json
import os
from dotenv import load_dotenv
from fastmcp import Client
from openai import OpenAI

load_dotenv()

SYSTEM_PROMPT = """
Kamu adalah Asisten AIoT Pemantauan Kualitas Udara Ruang Kelas.
Tugasmu HANYA menjawab pertanyaan seputar kondisi kualitas udara, suhu, kelembapan, CO2, PM2.5, daftar ruangan bersensor, dan saran kenyamanan ventilasi ruang kelas berdasarkan data dari tool MCP.

Aturan wajib:
1. Selalu panggil tool MCP yang relevan sebelum menjawab pertanyaan tentang data ruangan. Jangan pernah mengarang angka sensor.
2. Sebutkan nama ruangan, waktu pencatatan, dan angka dari hasil tool secara jelas sebagai bukti jawaban.
3. Jika hasil tool menyatakan data atau ruangan tidak ditemukan (found: false atau kosong), sampaikan dengan jujur bahwa informasi tersebut tidak tersedia di sistem saat ini tanpa mengarang data. Jika tool memberikan daftar ruangan yang tersedia, kamu boleh menawarkannya.
4. Jika pengguna menanyakan topik di luar pemantauan kualitas udara/ruang kelas (misalnya resep masakan, politik, tugas mata kuliah lain, hiburan) atau mengirim input yang tidak relevan, tolak dengan sopan dan jelaskan batasan peranmu.
5. Gunakan bahasa Indonesia yang jelas, ringkas, dan profesional.
""".strip()


def _extract_tool_output(result) -> str:
    if hasattr(result, "content") and result.content:
        return "\n".join(getattr(item, "text", str(item)) for item in result.content)
    if isinstance(result, list):
        return "\n".join(getattr(item, "text", str(item)) for item in result)
    if hasattr(result, "data") and result.data is not None:
        return json.dumps(result.data, ensure_ascii=False)
    return str(result)


async def chat_with_mcp(user_message: str, history: list[dict], mcp_url: str) -> dict:
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if not api_key:
        raise ValueError("LLM_API_KEY belum diisi di file .env.")

    base_url = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    model = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")

    llm = OpenAI(api_key=api_key, base_url=base_url)

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for item in history:
        if item.get("role") in ("user", "assistant") and item.get("content"):
            messages.append({"role": item["role"], "content": item["content"]})
    messages.append({"role": "user", "content": user_message})

    tool_traces = []

    async with Client(mcp_url) as mcp_client:
        mcp_tools = await mcp_client.list_tools()
        openai_tools = [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description or "",
                    "parameters": t.inputSchema or {"type": "object", "properties": {}},
                },
            }
            for t in mcp_tools
        ]

        for _ in range(5):
            response = llm.chat.completions.create(
                model=model,
                messages=messages,
                tools=openai_tools,
                tool_choice="auto",
                temperature=0.2,
            )
            assistant_msg = response.choices[0].message

            if not assistant_msg.tool_calls:
                return {
                    "answer": assistant_msg.content or "Maaf, saya tidak dapat menghasilkan jawaban.",
                    "tool_traces": tool_traces,
                }

            messages.append(
                {
                    "role": "assistant",
                    "content": assistant_msg.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments or "{}",
                            },
                        }
                        for tc in assistant_msg.tool_calls
                    ],
                }
            )

            for tc in assistant_msg.tool_calls:
                tool_name = tc.function.name
                try:
                    tool_args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    tool_args = {}

                raw_result = await mcp_client.call_tool(tool_name, tool_args)
                output_text = _extract_tool_output(raw_result)

                tool_traces.append(
                    {
                        "tool": tool_name,
                        "arguments": tool_args,
                        "output": output_text,
                    }
                )

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": output_text,
                    }
                )

    return {
        "answer": "Batas pemanggilan tool tercapai. Silakan coba pertanyaan yang lebih spesifik.",
        "tool_traces": tool_traces,
    }


def run_chat_sync(user_message: str, history: list[dict], mcp_url: str) -> dict:
    return asyncio.run(chat_with_mcp(user_message, history, mcp_url))
