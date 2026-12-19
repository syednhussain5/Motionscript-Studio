// Export a compiled program as an animated GIF or a video.
import { GIFEncoder, applyPalette, quantize } from "gifenc";
import { Machine, analyse } from "./machine.js";
import { Player } from "./player.js";
import { drawScene } from "./renderer.js";

const GIF_FRAME_MS = 40;                // 25 frames per second
const MAX_GIF_MS = 60_000;
const VIDEO_TYPES = ["video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm", "video/mp4"];

function newCanvas(program) {
  const canvas = document.createElement("canvas");
  canvas.width = program.width;
  canvas.height = program.height;
  return canvas;
}

/** Frames are taken at exact logical times, so the result does not depend on speed. */
export async function exportGif(program, onProgress) {
  const { duration } = analyse(program);
  if (duration > MAX_GIF_MS) throw new Error("GIF export is limited to 60 seconds. Use video instead.");
  const canvas = newCanvas(program);
  const context = canvas.getContext("2d", { willReadFrequently: true });
  const machine = new Machine(program);
  const gif = GIFEncoder();
  const frames = Math.ceil(duration / GIF_FRAME_MS);

  for (let frame = 0; frame <= frames; frame++) {
    machine.advanceTo(Math.min(frame * GIF_FRAME_MS, duration));
    drawScene(context, program, machine.scene());
    const { data } = context.getImageData(0, 0, canvas.width, canvas.height);
    const palette = quantize(data, 256);
    gif.writeFrame(applyPalette(data, palette), canvas.width, canvas.height, { palette, delay: GIF_FRAME_MS });
    if (frame % 5 === 0) {
      onProgress(frame / Math.max(1, frames));
      await new Promise((resolve) => setTimeout(resolve));   // keep the page responsive
    }
  }
  gif.finish();
  return { blob: new Blob([gif.bytes()], { type: "image/gif" }), extension: "gif" };
}

/** Records the canvas while it plays, so it takes as long as the animation. */
export function exportVideo(program, onProgress) {
  const type = VIDEO_TYPES.find((candidate) => window.MediaRecorder?.isTypeSupported(candidate));
  if (!type) throw new Error("This browser cannot record video. Use GIF instead.");
  const canvas = newCanvas(program);
  const context = canvas.getContext("2d");

  return new Promise((resolve, reject) => {
    const chunks = [];
    const recorder = new MediaRecorder(canvas.captureStream(60), { mimeType: type, videoBitsPerSecond: 4_000_000 });
    const player = new Player(program, () => {
      drawScene(context, program, player.machine.scene());
      onProgress(player.duration ? player.time / player.duration : 1);
      if (!player.playing && player.time >= player.duration) setTimeout(() => recorder.stop(), 150);
    });
    recorder.ondataavailable = (event) => chunks.push(event.data);
    recorder.onerror = () => { player.dispose(); reject(new Error("Video recording failed.")); };
    recorder.onstop = () => resolve({
      blob: new Blob(chunks, { type: type.split(";")[0] }),
      extension: type.startsWith("video/mp4") ? "mp4" : "webm",
    });
    recorder.onstart = () => player.play();
    drawScene(context, program, player.machine.scene());
    recorder.start();
  });
}
