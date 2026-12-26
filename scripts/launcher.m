/* Beluga.app as people download it (scripts/make_dmg.sh). build_app.sh uses the smaller launcher.c, because a developer's Mac already has everything.
 *
 * The first time, it shows the setup window (app/setup.html): the language, then the downloads, which scripts/setup_python.sh does. After that it puts
 * this version's code in ~/Library/Application Support/Beluga/code, starts run.sh and stays alive while Beluga runs: macOS asks for Accessibility,
 * Screen Recording, Microphone and Camera in the name of this signed program, not in Python's.
 *
 * For tests: BELUGA_SETUP_TEST=<folder> runs the setup without showing a window, clicks through it, and saves a picture of each step there.
 */
#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>
#include <signal.h>
#include <spawn.h>
#include <sys/wait.h>

extern char **environ;
static pid_t child = 0;
static void forward(int sig) { if (child > 0) kill(child, sig); }

static NSString *home(void) { const char *h = getenv("HOME"); return h ? @(h) : NSHomeDirectory(); }
static NSString *state(NSString *name) { return [[home() stringByAppendingPathComponent:@"Library/Application Support/Beluga"] stringByAppendingPathComponent:name]; }
static NSString *inside(NSString *name) { return [NSBundle.mainBundle.resourcePath stringByAppendingPathComponent:name]; }

static int run(NSArray<NSString *> *command) {
    NSTask *t = [NSTask new];
    t.executableURL = [NSURL fileURLWithPath:command[0]];
    t.arguments = [command subarrayWithRange:NSMakeRange(1, command.count - 1)];
    if (![t launchAndReturnError:nil]) return -1;
    [t waitUntilExit];
    return t.terminationStatus;
}

static BOOL everythingIsHere(void) { return run(@[@"/bin/bash", inside(@"code/scripts/setup_python.sh"), @"--check"]) == 0; }

/* Beluga runs from its folder in Application Support, not from inside the app: a new version of the app replaces it here. */
static BOOL putCodeInPlace(void) {
    NSFileManager *files = NSFileManager.defaultManager;
    NSString *new = [NSString stringWithContentsOfFile:inside(@"code/VERSION") encoding:NSUTF8StringEncoding error:nil];
    NSString *old = [NSString stringWithContentsOfFile:state(@"code/VERSION") encoding:NSUTF8StringEncoding error:nil];
    if (new && [new isEqualToString:old]) return YES;
    [files createDirectoryAtPath:state(@"") withIntermediateDirectories:YES attributes:nil error:nil];
    [files removeItemAtPath:state(@"code.new") error:nil];
    if (![files copyItemAtPath:inside(@"code") toPath:state(@"code.new") error:nil]) return NO;
    [files removeItemAtPath:state(@"code") error:nil];
    if (![files moveItemAtPath:state(@"code.new") toPath:state(@"code") error:nil]) return NO;
    [files removeItemAtPath:state(@"README.md") error:nil];
    [files copyItemAtPath:inside(@"code/MEMORY.md") toPath:state(@"README.md") error:nil];
    return YES;
}

static int runBeluga(void) {
    signal(SIGTERM, forward);
    signal(SIGINT, forward);
    signal(SIGHUP, forward);
    char *args[] = {"/bin/bash", (char *)inside(@"run.sh").fileSystemRepresentation, NULL};
    if (posix_spawn(&child, "/bin/bash", NULL, NULL, args, environ) != 0) return 1;
    int status = 0;
    while (waitpid(child, &status, 0) < 0) {}
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}

@interface Setup : NSObject <NSApplicationDelegate, NSWindowDelegate, WKScriptMessageHandler, WKNavigationDelegate>
@property NSWindow *window;
@property WKWebView *page;
@property NSTask *getting;
@property id<NSObject> awake;
@property NSString *test;
@property NSMutableString *rest;
@property NSString *why;
@end

@implementation Setup
- (void)applicationDidFinishLaunching:(NSNotification *)note {
    const char *t = getenv("BELUGA_SETUP_TEST");
    self.test = t ? @(t) : nil;
    WKWebViewConfiguration *with = [WKWebViewConfiguration new];
    [with.userContentController addScriptMessageHandler:self name:@"setup"];
    NSRect frame = NSMakeRect(0, 0, 480, 660);
    self.page = [[WKWebView alloc] initWithFrame:frame configuration:with];
    self.page.navigationDelegate = self;
    self.window = [[NSWindow alloc] initWithContentRect:frame styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable | NSWindowStyleMaskFullSizeContentView
                                                backing:NSBackingStoreBuffered defer:NO];
    self.window.title = @"Beluga";
    self.window.titlebarAppearsTransparent = YES;
    self.window.titleVisibility = NSWindowTitleHidden;
    self.window.movableByWindowBackground = YES;
    self.window.releasedWhenClosed = NO;
    self.window.contentView = self.page;
    self.window.delegate = self;
    [self.window center];
    [self.page loadFileURL:[NSURL fileURLWithPath:inside(@"setup.html")] allowingReadAccessToURL:[NSURL fileURLWithPath:NSBundle.mainBundle.resourcePath]];
    if (self.test) return;
    [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
    [self menu];
    [self.window makeKeyAndOrderFront:nil];
    [NSApp activateIgnoringOtherApps:YES];
}

- (void)menu {
    NSMenu *bar = [NSMenu new], *app = [NSMenu new];
    NSMenuItem *item = [bar addItemWithTitle:@"" action:nil keyEquivalent:@""];
    [app addItemWithTitle:@"Hide Beluga" action:@selector(hide:) keyEquivalent:@"h"];
    [app addItemWithTitle:@"Quit Beluga" action:@selector(terminate:) keyEquivalent:@"q"];
    item.submenu = app;
    NSApp.mainMenu = bar;
}

- (void)js:(NSString *)call { [self.page evaluateJavaScript:call completionHandler:nil]; }

- (void)webView:(WKWebView *)view didFinishNavigation:(WKNavigation *)done {
    NSURL *where = [NSURL fileURLWithPath:home()];
    NSNumber *free = nil;
    [where getResourceValue:&free forKey:NSURLVolumeAvailableCapacityForImportantUsageKey error:nil];
    NSString *path = NSBundle.mainBundle.bundlePath;
    BOOL moveFirst = [path hasPrefix:@"/Volumes/"] || [path containsString:@"/AppTranslocation/"];        // opened from the disk image: it would be gone after ejecting it
    NSString *speaks = [NSLocale.preferredLanguages.firstObject hasPrefix:@"zh"] ? @"zh" : @"en";
    [self js:[NSString stringWithFormat:@"setup.start({free: %.1f, move: %@, speaks: '%@', test: %@})", free.doubleValue / 1e9, moveFirst && !self.test ? @"true" : @"false", speaks, self.test ? @"true" : @"false"]];
}

/* The page is Beluga's own file; a link opens in the browser. */
- (void)webView:(WKWebView *)view decidePolicyForNavigationAction:(WKNavigationAction *)action decisionHandler:(void (^)(WKNavigationActionPolicy))decide {
    if (action.request.URL.isFileURL) return decide(WKNavigationActionPolicyAllow);
    if (action.navigationType == WKNavigationTypeLinkActivated) [NSWorkspace.sharedWorkspace openURL:action.request.URL];
    decide(WKNavigationActionPolicyCancel);
}

- (void)userContentController:(WKUserContentController *)from didReceiveScriptMessage:(WKScriptMessage *)message {
    NSDictionary *m = [message.body isKindOfClass:NSDictionary.class] ? message.body : @{};
    NSString *kind = m[@"kind"];
    if ([kind isEqual:@"language"] && [@[@"en", @"zh"] containsObject:m[@"use"]]) {
        [NSFileManager.defaultManager createDirectoryAtPath:state(@"") withIntermediateDirectories:YES attributes:nil error:nil];
        [m[@"use"] writeToFile:state(@"language") atomically:YES encoding:NSUTF8StringEncoding error:nil];
    } else if ([kind isEqual:@"get"]) [self get];
    else if ([kind isEqual:@"open"]) [self open];
    else if ([kind isEqual:@"quit"]) [NSApp terminate:nil];
    else if ([kind isEqual:@"look"] && self.test) {
        if (![m[@"fits"] boolValue]) printf("cut off: %s\n", [m[@"name"] UTF8String]), fflush(stdout);
        [self picture:m[@"name"] then:m[@"then"]];
    }
}

- (void)get {
    if (self.getting.running) return;
    self.awake = [NSProcessInfo.processInfo beginActivityWithOptions:NSActivityUserInitiated | NSActivityIdleSystemSleepDisabled reason:@"Beluga is downloading what it needs"];
    self.rest = [NSMutableString new];
    self.why = @"";
    NSTask *t = self.getting = [NSTask new];
    t.executableURL = [NSURL fileURLWithPath:@"/bin/bash"];
    t.arguments = @[inside(@"code/scripts/setup_python.sh")];
    NSMutableDictionary *env = NSProcessInfo.processInfo.environment.mutableCopy;
    env[@"BELUGA_STEPS"] = @"1";
    env[@"PYTHONUNBUFFERED"] = @"1";
    t.environment = env;
    NSPipe *says = [NSPipe pipe];
    t.standardOutput = says;
    [NSFileManager.defaultManager createFileAtPath:state(@"setup.log") contents:nil attributes:nil];
    t.standardError = [NSFileHandle fileHandleForWritingAtPath:state(@"setup.log")] ?: NSFileHandle.fileHandleWithNullDevice;
    __weak Setup *me = self;
    says.fileHandleForReading.readabilityHandler = ^(NSFileHandle *h) {
        NSData *data = h.availableData;
        if (!data.length) { h.readabilityHandler = nil; return; }
        NSString *words = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
        dispatch_async(dispatch_get_main_queue(), ^{ [me heard:words ?: @""]; });
    };
    t.terminationHandler = ^(NSTask *ended) {
        dispatch_async(dispatch_get_main_queue(), ^{
            if (me.awake) [NSProcessInfo.processInfo endActivity:me.awake];
            me.awake = nil;
            if (ended.terminationStatus == 0) [me js:@"setup.done()"];
            else [me js:[NSString stringWithFormat:@"setup.failed('%@')", me.why]];
        });
    };
    if (![t launchAndReturnError:nil]) [self js:@"setup.failed('start')"];
}

/* Lines such as "@voice 42" and "@error python", in pieces as they come. */
- (void)heard:(NSString *)words {
    [self.rest appendString:words];
    NSMutableArray<NSString *> *lines = [self.rest componentsSeparatedByString:@"\n"].mutableCopy;
    self.rest = [lines.lastObject mutableCopy];
    [lines removeLastObject];
    for (NSString *line in lines) {
        NSArray<NSString *> *p = [line componentsSeparatedByString:@" "];
        if (p.count != 2 || ![line hasPrefix:@"@"]) continue;
        NSString *what = [p[0] substringFromIndex:1];
        if ([what isEqual:@"error"]) self.why = [[p[1] componentsSeparatedByCharactersInSet:NSCharacterSet.letterCharacterSet.invertedSet] componentsJoinedByString:@""];
        else if ([@[@"python", @"packages", @"voice"] containsObject:what]) [self js:[NSString stringWithFormat:@"setup.step('%@', %d)", what, p[1].intValue]];
    }
}

- (void)open {
    if (!putCodeInPlace()) return [self js:@"setup.failed('code')"];
    if (self.test) { printf("ready\n"); exit(0); }
    /* Beluga starts as a fresh copy of this app, once this one has ended: the setup window was an ordinary app, Beluga lives in the menu bar. */
    NSTask *t = [NSTask new];
    t.executableURL = [NSURL fileURLWithPath:@"/bin/sh"];
    t.arguments = @[@"-c", @"while kill -0 \"$0\" 2>/dev/null; do sleep 0.1; done; open \"$1\"", [NSString stringWithFormat:@"%d", getpid()], NSBundle.mainBundle.bundlePath];
    [t launchAndReturnError:nil];
    [NSApp terminate:nil];
}

- (void)picture:(NSString *)name then:(NSString *)next {
    [self.page takeSnapshotWithConfiguration:nil completionHandler:^(NSImage *image, NSError *error) {
        NSBitmapImageRep *rep = image ? [NSBitmapImageRep imageRepWithData:image.TIFFRepresentation] : nil;
        [[rep representationUsingType:NSBitmapImageFileTypePNG properties:@{}] writeToFile:[self.test stringByAppendingPathComponent:[name.lastPathComponent stringByAppendingString:@".png"]] atomically:YES];
        [self js:next ?: @""];
    }];
}

- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)app { return YES; }
- (void)applicationWillTerminate:(NSNotification *)note {                     // what is already here stays; the next time goes on from there
    if (self.getting.running) { self.getting.terminationHandler = nil; run(@[@"/usr/bin/pkill", @"-P", [NSString stringWithFormat:@"%d", self.getting.processIdentifier]]); [self.getting terminate]; }
}
@end

int main(int argc, char **argv) {
    @autoreleasepool {
        if (!getenv("BELUGA_SETUP_TEST") && everythingIsHere() && putCodeInPlace()) return runBeluga();
        Setup *setup = [Setup new];
        NSApplication *app = NSApplication.sharedApplication;
        app.delegate = setup;
        [app run];
    }
    return 0;
}
