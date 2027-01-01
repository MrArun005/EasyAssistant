// One request per process. No shell evaluator or persistent privileges.
#import <AppKit/AppKit.h>
#import <ApplicationServices/ApplicationServices.h>
#import <CoreAudio/CoreAudio.h>
#import <CoreWLAN/CoreWLAN.h>
#import <IOBluetooth/IOBluetooth.h>
#import <stdio.h>

static void fail(NSString *why) __attribute__((noreturn));
static void fail(NSString *why) {
    fprintf(stderr, "%s\n", why.UTF8String);
    exit(1);
}
static BOOL eq(NSString *a, NSString *b) { return [a isEqualToString:b]; }
static BOOL waitUpTo(int seconds, BOOL (^test)(void)) {
    for (int i=0; i<seconds*10; i++) {
        if (test()) return YES;
        [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.1]];
    }
    return test();
}
static BOOL waitFor(BOOL (^test)(void)) { return waitUpTo(4,test); }
static NSDictionary *verified(BOOL ok, id actual) {
    return @{@"verified": @(ok), @"observed":actual};
}
static NSDictionary *describeApp(NSRunningApplication *app) {
    return @{@"name":app.localizedName ?: @"", @"bundle":app.bundleIdentifier ?: @"",
             @"pid":@(app.processIdentifier).stringValue, @"hidden":@(app.hidden), @"active":@(app.active)};
}
static id applications(NSDictionary *p) {
    NSString *op=p[@"operation"], *action=p[@"action"];
    if (eq(op,@"running_apps")) {
        NSMutableArray *list=[NSMutableArray array];
        for (NSRunningApplication *app in NSWorkspace.sharedWorkspace.runningApplications)
            if (app.activationPolicy==NSApplicationActivationPolicyRegular) [list addObject:describeApp(app)];
        return list;
    }
    NSRunningApplication *app=[NSRunningApplication runningApplicationWithProcessIdentifier:[p[@"pid"] intValue]];
    if (!app || app.terminated || app.activationPolicy!=NSApplicationActivationPolicyRegular ||
        !eq(app.bundleIdentifier,p[@"bundle"])) fail(@"App changed. Refresh running_apps.");
    BOOL (^done)(void) = ^BOOL{
        if (eq(action,@"quit")) return app.terminated;
        if (app.terminated) return NO;
        if (eq(action,@"activate")) return app.active;
        if (eq(action,@"hide")) return app.hidden;
        return !app.hidden;
    };
    if (!done()) {
        if (eq(action,@"quit")) {
            if ([app.bundleIdentifier isEqualToString:@"com.apple.finder"]) fail(@"Finder quit excluded");
            [app terminate];
        } else if (eq(action,@"activate")) {
            [app unhide];
            [app activateWithOptions:0];
        } else if (eq(action,@"hide")) [app hide];
        else if (eq(action,@"show")) [app unhide];
        else fail(@"Unknown application action");
    }
    BOOL ok=waitFor(done);
    return verified(ok, app.terminated ? @{@"terminated":@YES} : describeApp(app));
}

static AudioObjectPropertyAddress prop(AudioObjectPropertySelector key, AudioObjectPropertyScope scope) {
    return (AudioObjectPropertyAddress){key,scope,kAudioObjectPropertyElementMain};
}
static UInt32 sizeOfProperty(AudioObjectID obj, AudioObjectPropertyAddress key) {
    UInt32 bytes=0;
    if (AudioObjectGetPropertyDataSize(obj,&key,0,NULL,&bytes)!=noErr) return 0;
    return bytes;
}
static AudioDeviceID currentDevice(BOOL output) {
    AudioObjectPropertyAddress key=prop(output ? kAudioHardwarePropertyDefaultOutputDevice :
        kAudioHardwarePropertyDefaultInputDevice,kAudioObjectPropertyScopeGlobal);
    AudioDeviceID device=kAudioObjectUnknown;
    UInt32 bytes=sizeof(device);
    if (AudioObjectGetPropertyData(kAudioObjectSystemObject,&key,0,NULL,&bytes,&device)!=noErr)
        return kAudioObjectUnknown;
    return device;
}
static id audio(NSDictionary *p) {
    AudioObjectPropertyAddress key=prop(kAudioHardwarePropertyDevices,kAudioObjectPropertyScopeGlobal);
    UInt32 bytes=sizeOfProperty(kAudioObjectSystemObject,key);
    if (!bytes) fail(@"No Core Audio devices");
    NSMutableData *buf=[NSMutableData dataWithLength:bytes];
    if (AudioObjectGetPropertyData(kAudioObjectSystemObject,&key,0,NULL,&bytes,buf.mutableBytes)!=noErr)
        fail(@"Refresh audio devices");
    const AudioDeviceID *ids=buf.bytes;
    NSMutableArray *rows=[NSMutableArray array];
    BOOL setting=eq(p[@"operation"],@"audio_route"), output=eq(p[@"direction"],@"output");
    AudioDeviceID target=kAudioObjectUnknown;
    for (NSUInteger i=0; i<bytes/sizeof(AudioDeviceID); i++) {
        AudioDeviceID d=ids[i];
        CFStringRef ref=NULL;
        UInt32 len=sizeof(ref);
        AudioObjectPropertyAddress nameKey=prop(kAudioObjectPropertyName,kAudioObjectPropertyScopeGlobal);
        if (AudioObjectGetPropertyData(d,&nameKey,0,NULL,&len,&ref)!=noErr || !ref) continue;
        NSString *name=CFBridgingRelease(ref);
        BOOL inputOK=sizeOfProperty(d,prop(kAudioDevicePropertyStreams,kAudioDevicePropertyScopeInput))>0;
        BOOL outputOK=sizeOfProperty(d,prop(kAudioDevicePropertyStreams,kAudioDevicePropertyScopeOutput))>0;
        [rows addObject:@{@"device":@(d).stringValue,@"name":name,@"input":@(inputOK),@"output":@(outputOK),
                          @"defaultInput":@(currentDevice(NO)==d),@"defaultOutput":@(currentDevice(YES)==d)}];
        if (setting && eq(@(d).stringValue,p[@"device"]) && eq(name,p[@"name"]) && (output ? outputOK : inputOK)) target=d;
    }
    if (!setting) return rows;
    if (!target) fail(@"Device changed or wrong direction. Refresh audio_devices.");
    key=prop(output ? kAudioHardwarePropertyDefaultOutputDevice : kAudioHardwarePropertyDefaultInputDevice,
             kAudioObjectPropertyScopeGlobal);
    AudioDeviceID previous=currentDevice(output);
    if (previous!=target && AudioObjectSetPropertyData(kAudioObjectSystemObject,&key,0,NULL,sizeof(target),&target)!=noErr)
        fail(@"Core Audio refused route");
    BOOL ok=waitFor(^BOOL{ return currentDevice(output)==target; });
    return @{@"previous":@(previous).stringValue,@"current":@(currentDevice(output)).stringValue,@"verified":@(ok)};
}

static id wifi(NSDictionary *p) {
    CWInterface *iface=CWWiFiClient.sharedWiFiClient.interface;
    if (!iface) fail(@"No default Wi-Fi interface");
    if (eq(p[@"operation"],@"wifi_status"))
        return @{@"interface":iface.interfaceName ?: @"", @"power":@(iface.powerOn),
                 @"channel":@(iface.wlanChannel.channelNumber), @"transmitMbps":@(iface.transmitRate)};
    BOOL want=eq(p[@"state"],@"on");
    NSError *error=nil;
    if (iface.powerOn!=want && ![iface setPower:want error:&error])
        fail(error.localizedDescription ?: @"Cannot switch Wi-Fi power");
    BOOL ok=waitFor(^BOOL{ return iface.powerOn==want; });
    return verified(ok,@(iface.powerOn));
}

static id bluetooth(NSDictionary *p) {
    NSArray *paired=[IOBluetoothDevice pairedDevices];
    NSMutableArray *rows=[NSMutableArray array];
    IOBluetoothDevice *target=nil;
    for (IOBluetoothDevice *device in paired) {
        if (!device.name.length) continue;
        [rows addObject:@{@"name":device.name, @"connected":@([device isConnected])}];
        if (eq(device.name,p[@"name"])) {
            if (target) fail(@"Ambiguous Bluetooth device name");
            target=device;
        }
    }
    if (eq(p[@"operation"],@"bluetooth_devices")) return rows;
    if (!target) fail(@"No paired device matches");
    BOOL connect=eq(p[@"action"],@"connect");
    if ([target isConnected]!=connect) {
        IOReturn rc=connect ? [target openConnection] : [target closeConnection];
        if (rc!=kIOReturnSuccess) fail(@"Bluetooth Classic connection change refused");
    }
    BOOL ok=waitFor(^BOOL{ return [target isConnected]==connect; });
    return verified(ok,@{@"name":target.name ?: @"", @"connected":@([target isConnected])});
}

static NSDictionary *modeInfo(CGDisplayModeRef mode) {
    return @{@"mode":@(CGDisplayModeGetIODisplayModeID(mode)).stringValue,
             @"width":@(CGDisplayModeGetWidth(mode)), @"height":@(CGDisplayModeGetHeight(mode)),
             @"pixelsWide":@(CGDisplayModeGetPixelWidth(mode)), @"hz":@(CGDisplayModeGetRefreshRate(mode))};
}
static NSDictionary *currentMode(CGDirectDisplayID d) {
    CGDisplayModeRef m=CGDisplayCopyDisplayMode(d);
    if (!m) return @{};
    NSDictionary *info=modeInfo(m);
    CGDisplayModeRelease(m);
    return info;
}
static BOOL keepMode(void) {
    NSTask *task=[NSTask new];
    task.executableURL=[NSURL fileURLWithPath:@"/usr/bin/osascript"];
    task.arguments=@[@"-e", @"set dlgResult to display dialog \"Keep the new display mode?\" buttons {\"Revert\",\"Keep\"} default button \"Revert\" cancel button \"Revert\" giving up after 12\nif (gave up of dlgResult) then error number -128"];
    task.standardOutput=NSFileHandle.fileHandleWithNullDevice;
    if (![task launchAndReturnError:nil]) return NO;
    for (int i=0; i<160 && task.running; i++) [NSThread sleepForTimeInterval:0.1];
    if (task.running) { [task terminate]; return NO; }
    return task.terminationStatus==0;
}
static id displays(NSDictionary *p) {
    NSString *op=p[@"operation"];
    NSMutableArray *rows=[NSMutableArray array];
    NSScreen *match=nil;
    for (NSScreen *screen in NSScreen.screens) {
        NSNumber *sid=screen.deviceDescription[@"NSScreenNumber"];
        if (!sid) continue;
        CGDirectDisplayID d=sid.unsignedIntValue;
        NSRect area=screen.visibleFrame;
        CGFloat top=NSMaxY(NSScreen.screens.firstObject.frame)-NSMaxY(area);
        [rows addObject:@{@"display":sid.stringValue,@"name":screen.localizedName,@"main":@(CGDisplayIsMain(d)),
          @"visible":@[@(NSMinX(area)),@(top),@(NSWidth(area)),@(NSHeight(area))],@"current":currentMode(d)}];
        if (eq(sid.stringValue,p[@"display"])) match=screen;
    }
    if (eq(op,@"displays")) return rows;
    if (!match) fail(@"Refresh displays");
    CGDirectDisplayID d=[match.deviceDescription[@"NSScreenNumber"] unsignedIntValue];
    NSArray *modes __attribute__((objc_precise_lifetime)) = CFBridgingRelease(CGDisplayCopyAllDisplayModes(d,NULL));
    NSMutableArray *available=[NSMutableArray array];
    CGDisplayModeRef target=NULL;
    for (id item in modes) {
        CGDisplayModeRef mode=(__bridge CGDisplayModeRef)item;
        if (!CGDisplayModeIsUsableForDesktopGUI(mode)) continue;
        NSDictionary *info=modeInfo(mode);
        [available addObject:info];
        if (eq(info[@"mode"],p[@"mode"])) target=mode;
    }
    if (eq(op,@"display_modes")) return available;
    if (!target || !eq(p[@"name"],match.localizedName)) fail(@"Display or mode changed");
    CGDisplayModeRef old=CGDisplayCopyDisplayMode(d);
    if (!old) fail(@"Cannot save previous mode");
    NSDictionary *prior=modeInfo(old);
    if (eq(prior[@"mode"],p[@"mode"])) { CGDisplayModeRelease(old); return verified(YES,prior); }
    CGDisplayModeRetain(target);
    CGError rc=CGDisplaySetDisplayMode(d,target,NULL);
    CGDisplayModeRelease(target);
    BOOL keep=rc==kCGErrorSuccess && eq(currentMode(d)[@"mode"],p[@"mode"]) && keepMode();
    if (!keep && rc==kCGErrorSuccess) CGDisplaySetDisplayMode(d,old,NULL);
    CGDisplayModeRelease(old);
    NSDictionary *actual=currentMode(d);
    return @{@"verified":@(keep && eq(actual[@"mode"],p[@"mode"])),@"observed":actual,
             @"previous":prior,@"restored":@([actual isEqual:prior])};
}

static id dispatchRequest(NSDictionary *p) {
    NSString *op=p[@"operation"];
    if (eq(op,@"permissions_status"))
        return @{@"accessibility":@(AXIsProcessTrusted()),@"screenCapture":@(CGPreflightScreenCaptureAccess())};
    if (eq(op,@"launch_check")) {
        NSString *expected = [p[@"path"] stringByResolvingSymlinksInPath];
        // Large apps can take much longer than a settings change. This returns as soon as it is ready.
        BOOL running = waitUpTo(30,^BOOL{
            for (NSRunningApplication *candidate in [NSRunningApplication runningApplicationsWithBundleIdentifier:p[@"bundle"]]) {
                if (candidate.finishedLaunching && !candidate.terminated &&
                    eq(candidate.bundleURL.path.stringByResolvingSymlinksInPath,expected)) return YES;
            }
            return NO;
        });
        return @{@"verified":@(running)};
    }
    if (eq(op,@"running_apps") || eq(op,@"app_control")) return applications(p);
    if (eq(op,@"audio_devices") || eq(op,@"audio_route")) return audio(p);
    if (eq(op,@"wifi_status") || eq(op,@"wifi_power")) return wifi(p);
    if (eq(op,@"bluetooth_devices") || eq(op,@"bluetooth_connection")) return bluetooth(p);
    if (eq(op,@"displays") || eq(op,@"display_modes") || eq(op,@"display_mode")) return displays(p);
    fail(@"Unknown native operation");
}
int main(void) {
    @autoreleasepool {
        NSData *data=NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile;
        NSDictionary *p=[NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
        if (![p isKindOfClass:NSDictionary.class]) fail(@"Expected a JSON object");
        id result=dispatchRequest(p);
        NSData *out=[NSJSONSerialization dataWithJSONObject:result options:0 error:nil];
        if (!out) fail(@"Unable to encode native result");
        [NSFileHandle.fileHandleWithStandardOutput writeData:out];
    }
    return 0;
}
