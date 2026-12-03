// 测试用的假播放器：包名与 QQ 音乐相同，放一个声音文件，像它一样只在开始时上报一次进度。
// 用法：fakeqq 声音文件 起点秒 上报的进度 歌名 歌手 时长 记录文件
#import <AVFoundation/AVFoundation.h>
#import <AppKit/AppKit.h>
#import <MediaPlayer/MediaPlayer.h>
#include <time.h>
int main(int argc, char **argv) { @autoreleasepool {
    NSArray *a = NSProcessInfo.processInfo.arguments; NSApplication *app = NSApplication.sharedApplication;
    [app setActivationPolicy:NSApplicationActivationPolicyRegular];
    NSWindow *w = [[NSWindow alloc] initWithContentRect:NSMakeRect(60, 60, 260, 120) styleMask:NSWindowStyleMaskTitled backing:NSBackingStoreBuffered defer:NO];
    w.title = @"fake player"; [w orderFront:nil]; [app finishLaunching];
    NSError *e = nil; AVAudioPlayer *p = [[AVAudioPlayer alloc] initWithContentsOfURL:[NSURL fileURLWithPath:a[1]] error:&e];
    if (!p) { NSLog(@"%@", e); return 1; }
    MPRemoteCommandCenter *c = MPRemoteCommandCenter.sharedCommandCenter;
    for (MPRemoteCommand *r in @[c.playCommand, c.pauseCommand, c.togglePlayPauseCommand]) [r addTargetWithHandler:^(MPRemoteCommandEvent *x) { return MPRemoteCommandHandlerStatusSuccess; }];
    p.currentTime = [a[2] doubleValue]; if (![p play]) { NSLog(@"play failed"); return 2; }
    MPNowPlayingInfoCenter.defaultCenter.nowPlayingInfo = @{MPMediaItemPropertyTitle: a[4], MPMediaItemPropertyArtist: a[5], MPMediaItemPropertyPlaybackDuration: @([a[6] doubleValue]),
        MPNowPlayingInfoPropertyElapsedPlaybackTime: @([a[3] doubleValue]), MPNowPlayingInfoPropertyPlaybackRate: @1.0};
    MPNowPlayingInfoCenter.defaultCenter.playbackState = MPNowPlayingPlaybackStatePlaying;
    FILE *f = fopen([a[7] UTF8String], "w");
    [NSTimer scheduledTimerWithTimeInterval:0.25 repeats:YES block:^(NSTimer *t) {
        fprintf(f, "%.4f %.4f\n", clock_gettime_nsec_np(CLOCK_UPTIME_RAW) / 1e9, p.currentTime); fflush(f); if (!p.playing) exit(0); }];
    [app run];
} }
