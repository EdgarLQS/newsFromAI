import { execFile } from "node:child_process";
import { promisify } from "node:util";

const execFileAsync = promisify(execFile);

export type CommandRunner = (command: string, args: string[]) => Promise<{ stdout: string; stderr: string }>;

export const runCommand: CommandRunner = async (command, args) => {
  try {
    const { stdout, stderr } = await execFileAsync(command, args, {
      encoding: "utf8",
      maxBuffer: 10 * 1024 * 1024,
    });
    return { stdout: String(stdout ?? ""), stderr: String(stderr ?? "") };
  } catch (error) {
    const err = error as Error & { stdout?: string; stderr?: string; code?: unknown };
    const message = [
      `命令执行失败: ${command} ${args.join(" ")}`,
      err.message,
      err.stderr,
    ].filter(Boolean).join("\n");
    const wrapped = new Error(message);
    (wrapped as Error & { cause?: unknown }).cause = error;
    throw wrapped;
  }
};

export async function requireCommand(command: string, runner: CommandRunner = runCommand): Promise<void> {
  try {
    await runner(command, ["-version"]);
  } catch (error) {
    throw new Error(`找不到或无法执行命令 ${command}，请安装并确认 PATH 配置正确。${(error as Error).message}`);
  }
}

export async function probeMedia(filePath: string, runner: CommandRunner = runCommand): Promise<{
  durationMs: number;
  width?: number;
  height?: number;
  videoCodec?: string;
  audioCodec?: string;
  subtitleStreams: number;
}> {
  const command = process.env.FFPROBE ?? "ffprobe";
  let stdout = "";
  try {
    ({ stdout } = await runner(command, [
      "-v", "error",
      "-show_entries", "stream=codec_type,codec_name,width,height,duration:format=duration",
      "-of", "json",
      filePath,
    ]));
  } catch (error) {
    throw new Error(`无法读取媒体信息：${filePath}。请确认文件可访问且 FFprobe 可用。${(error as Error).message}`);
  }

  try {
    const parsed = JSON.parse(stdout || "{}");
    const streams: Array<Record<string, unknown>> = Array.isArray(parsed.streams) ? parsed.streams : [];
    const video = streams.find((stream) => stream.codec_type === "video");
    const audio = streams.find((stream) => stream.codec_type === "audio");
    const subtitleStreams = streams.filter((stream) => stream.codec_type === "subtitle").length;
    const durationSeconds = Number(parsed.format?.duration ?? video?.duration ?? audio?.duration ?? 0);
    return {
      durationMs: Number.isFinite(durationSeconds) && durationSeconds > 0 ? Math.round(durationSeconds * 1000) : 0,
      width: numberOrUndefined(video?.width),
      height: numberOrUndefined(video?.height),
      videoCodec: typeof video?.codec_name === "string" ? video.codec_name : undefined,
      audioCodec: typeof audio?.codec_name === "string" ? audio.codec_name : undefined,
      subtitleStreams,
    };
  } catch (error) {
    throw new Error(`无法解析媒体信息：${filePath}。FFprobe 输出不是有效 JSON。${(error as Error).message}`);
  }
}

function numberOrUndefined(value: unknown): number | undefined {
  const numberValue = Number(value);
  return Number.isFinite(numberValue) ? numberValue : undefined;
}
