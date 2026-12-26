// Beluga's ears for calls: streams the sound of chosen apps (such as Zoom) as 16 kHz mono 16-bit PCM on stdout.
//
//   hear_apps us.zoom.xos com.microsoft.teams2 ...   only these apps, including ones that open later
//   hear_apps --all                                   everything this Mac plays
//
// Uses ScreenCaptureKit, so it runs under Beluga's Screen Recording permission. No picture is used: the stream asks
// for the smallest, slowest video macOS allows and throws it away. Nothing is written to disk. It stops when stdin
// closes, so it can never outlive Beluga. Status lines go to stderr.
#import <CoreMedia/CoreMedia.h>
#import <Foundation/Foundation.h>
#import <ScreenCaptureKit/ScreenCaptureKit.h>
#include <unistd.h>

@interface Ears : NSObject <SCStreamOutput, SCStreamDelegate>
@property(strong) SCStream *stream;
@property(strong) NSArray<NSString *> *wanted;  // nil: everything
@property(strong) NSSet<NSNumber *> *hearing;   // process ids in the current filter
@property(strong) dispatch_queue_t queue;
@end

@implementation Ears
- (void)stream:(SCStream *)stream didOutputSampleBuffer:(CMSampleBufferRef)sample ofType:(SCStreamOutputType)type {
  if (type != SCStreamOutputTypeAudio || !CMSampleBufferDataIsReady(sample)) return;
  AudioBufferList list;
  CMBlockBufferRef block = NULL;
  if (CMSampleBufferGetAudioBufferListWithRetainedBlockBuffer(sample, NULL, &list, sizeof(list), NULL, NULL,
          kCMSampleBufferFlag_AudioBufferList_Assure16ByteAlignment, &block) != noErr) return;
  const float *in = list.mBuffers[0].mData;
  size_t n = list.mBuffers[0].mDataByteSize / sizeof(float);
  int16_t out[4096];
  for (size_t i = 0; i < n;) {
    size_t k = 0;
    for (; k < 4096 && i < n; k++, i++) {
      float v = in[i] > 1 ? 1 : in[i] < -1 ? -1 : in[i];
      out[k] = (int16_t)(v * 32767);
    }
    fwrite(out, sizeof(int16_t), k, stdout);
  }
  fflush(stdout);
  if (block) CFRelease(block);
}

- (void)stream:(SCStream *)stream didStopWithError:(NSError *)error {
  fprintf(stderr, "stopped: %s\n", error.localizedDescription.UTF8String);
  exit(3);
}

- (void)refresh {  // start, or follow apps that open or close during the call
  [SCShareableContent getShareableContentExcludingDesktopWindows:NO onScreenWindowsOnly:NO
                                               completionHandler:^(SCShareableContent *content, NSError *error) {
    if (!content.displays.count) {
      fprintf(stderr, "error: %s\n", error ? error.localizedDescription.UTF8String : "no display");
      if (!self.stream) exit(2);
      return;
    }
    SCContentFilter *filter;
    NSMutableSet *pids = [NSMutableSet set];
    if (self.wanted) {
      NSMutableArray *apps = [NSMutableArray array];
      for (SCRunningApplication *app in content.applications)
        if ([self.wanted containsObject:app.bundleIdentifier]) {
          [apps addObject:app];
          [pids addObject:@(app.processID)];
        }
      if (!apps.count && !self.stream) {
        fprintf(stderr, "waiting\n");
        return;
      }
      if (self.stream && [pids isEqualToSet:self.hearing]) return;
      filter = [[SCContentFilter alloc] initWithDisplay:content.displays[0] includingApplications:apps exceptingWindows:@[]];
    } else {
      if (self.stream) return;
      filter = [[SCContentFilter alloc] initWithDisplay:content.displays[0] excludingWindows:@[]];
    }
    self.hearing = pids;
    if (self.stream) {
      [self.stream updateContentFilter:filter completionHandler:^(NSError *e) {
        fprintf(stderr, e ? "error: %s\n" : "updated%s\n", e ? e.localizedDescription.UTF8String : "");
      }];
      return;
    }
    SCStreamConfiguration *config = [SCStreamConfiguration new];
    config.capturesAudio = YES;
    config.sampleRate = 16000;
    config.channelCount = 1;
    config.width = 2;
    config.height = 2;
    config.minimumFrameInterval = CMTimeMake(1, 1);
    config.showsCursor = NO;
    self.stream = [[SCStream alloc] initWithFilter:filter configuration:config delegate:self];
    NSError *e = nil;
    [self.stream addStreamOutput:self type:SCStreamOutputTypeScreen sampleHandlerQueue:self.queue error:&e];
    [self.stream addStreamOutput:self type:SCStreamOutputTypeAudio sampleHandlerQueue:self.queue error:&e];
    [self.stream startCaptureWithCompletionHandler:^(NSError *err) {
      if (err) {
        fprintf(stderr, "error: %s\n", err.localizedDescription.UTF8String);
        exit(2);
      }
      fprintf(stderr, "listening %lu\n", (unsigned long)pids.count);
    }];
  }];
}
@end

int main(int argc, const char **argv) {
  @autoreleasepool {
    Ears *ears = [Ears new];
    ears.queue = dispatch_queue_create("dev.beluga.ears", DISPATCH_QUEUE_SERIAL);
    if (argc < 2) return 64;
    if (strcmp(argv[1], "--all")) {
      NSMutableArray *ids = [NSMutableArray array];
      for (int i = 1; i < argc; i++) [ids addObject:@(argv[i])];
      ears.wanted = ids;
    }
    [ears refresh];
    [NSTimer scheduledTimerWithTimeInterval:5 repeats:YES block:^(NSTimer *t) { [ears refresh]; }];
    dispatch_async(dispatch_get_global_queue(0, 0), ^{
      char c;
      while (read(0, &c, 1) > 0) {}
      exit(0);
    });
    [[NSRunLoop mainRunLoop] run];
  }
  return 0;
}
