// 诊断用：输出系统「正在播放」里的全部字段（不含封面）。由 probe.py 调用。
ObjC.import("Foundation");
function run() {
  $.NSBundle.bundleWithPath("/System/Library/PrivateFrameworks/MediaRemote.framework/").load;
  const R = $.NSClassFromString("MRNowPlayingRequest"), item = R.localNowPlayingItem, out = { fields: {} };
  if (!item || item.isNil()) return JSON.stringify(out);
  const info = item.nowPlayingInfo, keys = info.allKeys;
  for (let i = 0; i < keys.count; i++) {
    const k = ObjC.unwrap(keys.objectAtIndex(i)); if (/Artwork.*Data/.test(k)) continue;
    out.fields[k] = ObjC.unwrap(info.objectForKey(k).description).slice(0, 3000);
  }
  for (const k of ["identifier", "metadata", "lyrics"]) {
    try { const v = item.valueForKey(k); out[k] = v && !v.isNil() ? ObjC.unwrap(v.description).slice(0, 6000) : null; } catch (e) { out[k] = "错误 " + e; }
  }
  return JSON.stringify(out);
}
