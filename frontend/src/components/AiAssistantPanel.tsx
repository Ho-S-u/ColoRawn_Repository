import React, { useState } from "react";
import { Bot, Send, Sparkles } from "lucide-react";
import { sendAiChatApi } from "../api";
import type {
  AiChatResponse,
  ColorAnalysisResponse,
  Palette,
} from "../types";

interface AiAssistantPanelProps {
  userId: string;
  analysis: ColorAnalysisResponse | null;
  palettes: Palette[];
  onSelectColor: (hex: string) => void;
  onRefreshPalettes: () => Promise<void>;
  onSaveColor: (
    paletteId: number,
    color: {
      hex: string;
      r: number;
      g: number;
      b: number;
      name_kr?: string;
      tone?: string;
      saturation?: number;
    }
  ) => Promise<void>;
}

interface ChatEntry {
  id: string;
  role: "user" | "assistant";
  content: string;
  meta?: AiChatResponse;
}

const PROMPT_SUGGESTIONS = [
  "이 색상과 비슷하면서 조금 더 따뜻한 색상을 추천해 줘.",
  "보라색과 잘 어울리는 색상 조합은 무엇일까?",
  "2026 UI 디자인 컬러 트렌드 검색해 줘.",
  "이 색상을 '내 작업 팔레트'에 저장해 줘.",
];

export const AiAssistantPanel: React.FC<AiAssistantPanelProps> = ({
  userId,
  analysis,
  palettes,
  onSelectColor,
  onRefreshPalettes,
  onSaveColor,
}) => {
  const [messages, setMessages] = useState<ChatEntry[]>([
    {
      id: "welcome",
      role: "assistant",
      content:
        "안녕하세요! ColoRawn AI 어시스턴트입니다. 현재 선택된 색상을 바탕으로 어울리는 색상 추천, 배색 원리, 최신 컬러 트렌드와 팔레트 저장을 도와드릴게요.",
    },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSend = async (promptText?: string) => {
    const text = (promptText ?? input).trim();
    if (!text || loading) return;

    const userMsg: ChatEntry = {
      id: `u-${Date.now()}`,
      role: "user",
      content: text,
    };
    const nextMessages = [...messages, userMsg];
    setMessages(nextMessages);
    if (!promptText) setInput("");
    setLoading(true);

    try {
      const historyPayload = nextMessages
        .filter((m) => m.id !== "welcome")
        .slice(-6)
        .map((m) => ({ role: m.role, content: m.content }));

      const selectedColorContext = analysis
        ? {
            hex: analysis.hex,
            rgb: analysis.rgb,
            hsv: analysis.hsv,
            tone: analysis.tone,
            saturation: analysis.saturation,
            cluster_id: analysis.cluster_id,
          }
        : null;

      const res = await sendAiChatApi(userId, {
        message: text,
        selected_color: selectedColorContext,
        history: historyPayload,
        use_rag: true,
        use_web_search: true,
      });

      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          content: res.reply,
          meta: res,
        },
      ]);

      // AI가 사용자 팔레트에 색상을 저장한 경우 팔레트 목록 새로고침
      if (
        res.tool_traces.some((t) => t.tool === "save_color_to_palette_tool")
      ) {
        await onRefreshPalettes();
      }
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: "assistant",
          content: `요청 처리 중 오류가 발생했습니다: ${
            err instanceof Error ? err.message : String(err)
          }`,
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="ai-panel">
      <div className="prompt-chips">
        {PROMPT_SUGGESTIONS.map((q) => (
          <button
            key={q}
            type="button"
            className="prompt-chip"
            onClick={() => handleSend(q)}
            disabled={loading}
          >
            <Sparkles size={12} /> {q}
          </button>
        ))}
      </div>

      <div className="chat-scroll">
        {messages.map((msg) => (
          <div key={msg.id} className={`chat-bubble ${msg.role}`}>
            <div className="chat-role-line">
              {msg.role === "assistant" ? (
                <>
                  <Bot size={14} /> <span>ColoRawn AI</span>
                </>
              ) : (
                <span>나</span>
              )}
            </div>

            <div className="chat-text">{msg.content}</div>

            {msg.meta && msg.meta.suggested_colors.length > 0 && (
              <div className="ai-color-chips">
                {msg.meta.suggested_colors.map((c) => (
                  <div key={c.hex} className="ai-swatch-pill">
                    <button
                      type="button"
                      className="swatch-action"
                      onClick={() => onSelectColor(c.hex)}
                      title="클릭하여 분석"
                    >
                      <span
                        className="swatch-dot"
                        style={{ backgroundColor: c.hex }}
                      />
                      <span className="mono">{c.hex}</span>
                      {c.name_kr && <span>{c.name_kr}</span>}
                    </button>
                    {palettes[0] &&
                      c.r !== undefined &&
                      c.g !== undefined &&
                      c.b !== undefined && (
                        <button
                          type="button"
                          className="mini-save-btn"
                          onClick={() =>
                            onSaveColor(palettes[0].id, {
                              hex: c.hex,
                              r: c.r!,
                              g: c.g!,
                              b: c.b!,
                              name_kr: c.name_kr,
                              tone: c.tone,
                              saturation: c.saturation,
                            })
                          }
                          title={`${palettes[0].name}에 저장`}
                        >
                          +
                        </button>
                      )}
                  </div>
                ))}
              </div>
            )}

            {msg.meta && msg.meta.web_sources.length > 0 && (
              <details className="trace-details">
                <summary>참고 웹 링크 ({msg.meta.web_sources.length})</summary>
                <ul>
                  {msg.meta.web_sources.map((w, i) => (
                    <li key={i}>
                      <a href={w.url} target="_blank" rel="noreferrer">
                        {w.title || w.url}
                      </a>
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </div>
        ))}
        {loading && (
          <div className="chat-bubble assistant">
            <div className="chat-text muted-text">
              AI가 요청하신 색상과 배색 정보를 분석하고 있습니다...
            </div>
          </div>
        )}
      </div>

      <form
        className="chat-input-form"
        onSubmit={(e) => {
          e.preventDefault();
          void handleSend();
        }}
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={
            analysis
              ? `${analysis.hex}에 대해 질문하거나 추천을 요청해 보세요...`
              : "색상 추천, 배색, 트렌드를 자유롭게 물어보세요..."
          }
          className="text-input"
        />
        <button
          type="submit"
          className="btn btn-primary"
          disabled={loading || !input.trim()}
        >
          <Send size={15} />
        </button>
      </form>
    </div>
  );
};
