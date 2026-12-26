/**
 * @jest-environment node
 */
import { renderToStaticMarkup } from "react-dom/server";

import { LIVE_CHANNELS, LiveTv } from "../live-tv";

describe("LiveTv (Batch 9, poster pattern Batch 17)", () => {
  it("renders a click-to-load poster + direct live link per channel, no eager iframe", () => {
    const html = renderToStaticMarkup(<LiveTv />);
    for (const ch of LIVE_CHANNELS) {
      // Direct YouTube live destination is always present...
      expect(html).toContain(`youtube.com/channel/${ch.channelId}/live`);
      // ...while the embed mounts only after the user clicks the poster.
      expect(html).not.toContain(`channel_id=${ch.channelId}`);
    }
    expect(html).not.toContain("<iframe");
    expect(html).toContain("اضغط لتشغيل البث المباشر"); // poster affordance (ar default)
  });

  it("carries at least five distinct verified channel ids", () => {
    const ids = LIVE_CHANNELS.map((c) => c.channelId);
    expect(new Set(ids).size).toBe(ids.length);
    expect(ids.length).toBeGreaterThanOrEqual(5);
    for (const id of ids) expect(id).toMatch(/^UC[\w-]{22}$/);
  });
});
