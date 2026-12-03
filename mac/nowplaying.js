// 小金桌面歌词 - 读取 macOS「正在播放」，由系统自带的 osascript 运行。
// macOS 15.4 起普通程序读不到这些信息，系统自带的 osascript 仍然可以。
// 不带参数：每 0.4 秒输出一行 JSON；带一个数字：发送播放控制命令（2 播放/暂停，4 下一首，5 上一首）。
ObjC.import("Foundation");
ObjC.bindFunction("getppid", ["int", []]);

const KEY = "kMRMediaRemoteNowPlayingInfo";

function read(R) {
  const path = R.localNowPlayingPlayerPath, item = R.localNowPlayingItem;
  if (!path || path.isNil() || !item || item.isNil()) return {};
  const client = path.client, info = item.nowPlayingInfo;
  if (!client || client.isNil() || !info || info.isNil()) return {};
  const get = k => { const v = info.valueForKey(KEY + k); return v && !v.isNil() ? v : null; };
  const val = k => { const v = get(k); return v ? ObjC.unwrap(v) : null; };
  const str = v => (v && !v.isNil() ? ObjC.unwrap(v) : "");
  const stamp = get("Timestamp");
  return {
    app: str(client.bundleIdentifier), parent: str(client.parentApplicationBundleIdentifier),
    title: val("Title") || "", artist: val("Artist") || "", album: val("Album") || "",
    duration: val("Duration"), elapsed: val("ElapsedTime"), stamp: stamp ? stamp.timeIntervalSince1970 : null,
    playing: Boolean(R.localIsPlaying),
  };
}

function run(argv) {
  $.NSBundle.bundleWithPath("/System/Library/PrivateFrameworks/MediaRemote.framework/").load;
  if (argv.length) {
    ObjC.bindFunction("MRMediaRemoteSendCommand", ["bool", ["int", "id"]]);
    $.MRMediaRemoteSendCommand(parseInt(argv[0]), $()); delay(0.2); return;
  }
  const R = $.NSClassFromString("MRNowPlayingRequest"), out = $.NSFileHandle.fileHandleWithStandardOutput, parent = $.getppid();
  while ($.getppid() === parent) {  // 主程序退出后自动结束
    let d;
    try { d = read(R); } catch (e) { d = { error: String(e) }; }
    out.writeData($(JSON.stringify(d) + "\n").dataUsingEncoding($.NSUTF8StringEncoding));
    delay(0.4);
  }
}
