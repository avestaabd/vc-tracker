package ir.vctracker.app

import org.json.JSONObject
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test

/** Runs only when VCT_MOCK_AI=http://127.0.0.1:8765/v1 points at the test server. */
class AiMockTest {
    @Test fun openaiAndAnthropicPaths() {
        val base = System.getenv("VCT_MOCK_AI") ?: ""
        assumeTrue(base.isNotEmpty())
        val oa = Ai.chatWith(JSONObject().put("id", "custom").put("kind", "openai"), base, "gpt-test", "k", "sys", "hi")
        println("openai: $oa"); assertTrue(oa.contains("urgent") && oa.contains("میان‌ترم"))
        val an = Ai.chatWith(JSONObject().put("id", "anthropic").put("kind", "anthropic"), base, "claude-haiku-5-5", "k", "sys", "hi")
        println("anthropic: $an"); assertTrue(an.contains("exams"))
    }
}
