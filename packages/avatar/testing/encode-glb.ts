// Packs a glTF description and its binary data into one GLB file.
export function encodeGlb(json: object, body = new Uint8Array(0)) {
  // Chunks are padded to four bytes, JSON with spaces.
  const text = new TextEncoder().encode(JSON.stringify(json) + "   ");
  const head = text.subarray(0, text.length - (text.length % 4));
  const tail = body.length ? 8 + body.length : 0;
  const bytes = new Uint8Array(20 + head.length + tail);
  const view = new DataView(bytes.buffer);
  [0x46546c67, 2, bytes.length, head.length, 0x4e4f534a].forEach((n, i) =>
    view.setUint32(i * 4, n, true),
  );
  bytes.set(head, 20);
  if (tail) {
    view.setUint32(20 + head.length, body.length, true);
    view.setUint32(24 + head.length, 0x004e4942, true);
    bytes.set(body, 28 + head.length);
  }
  return bytes;
}
