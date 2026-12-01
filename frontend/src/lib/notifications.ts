"use client";

import { Capacitor } from "@capacitor/core";
import { apiFetch } from "./api";

export function playNotificationSound(soundName: string = "chime") {
  if (typeof window === "undefined") return;
  try {
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.connect(gain);
    gain.connect(ctx.destination);

    const freqs =
      soundName === "bell" ? [660, 880] : soundName === "soft" ? [440, 554] : [587.33, 880];
    osc.type = "sine";
    osc.frequency.setValueAtTime(freqs[0], ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(freqs[1], ctx.currentTime + 0.18);
    gain.gain.setValueAtTime(0.14, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.45);
    osc.start();
    osc.stop(ctx.currentTime + 0.46);
  } catch {
    // Audio playback blocked before user gesture
  }
}

export async function registerServiceWorkerAndPush(): Promise<{
  supported: boolean;
  permission: NotificationPermission | "unsupported";
  subscribed: boolean;
}> {
  if (typeof window === "undefined" || !("Notification" in window)) {
    return { supported: false, permission: "unsupported", subscribed: false };
  }

  const permission = Notification.permission;
  if ("serviceWorker" in navigator) {
    try {
      const reg = await navigator.serviceWorker.register("/sw.js");
      if (permission === "granted") {
        const { vapid_public_key } = await apiFetch<{ vapid_public_key: string }>("/notifications/vapid-key");
        const publicKey = vapid_public_key || process.env.NEXT_PUBLIC_VAPID_PUBLIC_KEY || "";
        if (publicKey && "pushManager" in reg) {
          const existing = await reg.pushManager.getSubscription();
          const sub =
            existing ||
            (await reg.pushManager.subscribe({
              userVisibleOnly: true,
              applicationServerKey: urlBase64ToUint8Array(publicKey),
            }));
          const json = sub.toJSON();
          await apiFetch("/notifications/subscribe", {
            method: "POST",
            body: JSON.stringify({
              platform: "web",
              endpoint: sub.endpoint,
              p256dh: json.keys?.p256dh,
              auth_key: json.keys?.auth,
              device_label: navigator.userAgent.slice(0, 60),
            }),
          });
          return { supported: true, permission, subscribed: true };
        }
      }
    } catch {
      // Fallback to in-app + local browser notifications
    }
  }
  return { supported: true, permission, subscribed: false };
}

export async function requestNotificationPermission(): Promise<NotificationPermission | "unsupported"> {
  if (Capacitor.isNativePlatform()) {
    try {
      const { LocalNotifications } = await import("@capacitor/local-notifications");
      const perm = await LocalNotifications.requestPermissions();
      const { PushNotifications } = await import("@capacitor/push-notifications");
      const pushPerm = await PushNotifications.requestPermissions();
      if (pushPerm.receive === "granted") {
        await PushNotifications.register();
        PushNotifications.addListener("registration", async (token) => {
          await apiFetch("/notifications/subscribe", {
            method: "POST",
            body: JSON.stringify({
              platform: "android_fcm",
              endpoint: `fcm://${token.value}`,
              fcm_token: token.value,
              device_label: "Android Capacitor",
            }),
          }).catch(() => undefined);
        });
      }
      return perm.display === "granted" ? "granted" : "denied";
    } catch {
      return "denied";
    }
  }

  if (typeof window === "undefined" || !("Notification" in window)) return "unsupported";
  const result = await Notification.requestPermission();
  if (result === "granted") {
    await registerServiceWorkerAndPush();
  }
  return result;
}

export async function scheduleNativeAndroidReminder(idNum: number, title: string, body: string, triggerAtIso: string) {
  if (!Capacitor.isNativePlatform()) return;
  try {
    const { LocalNotifications } = await import("@capacitor/local-notifications");
    await LocalNotifications.schedule({
      notifications: [
        {
          id: idNum,
          title,
          body,
          schedule: { at: new Date(triggerAtIso), allowWhileIdle: true },
          actionTypeId: "LIFEOS_REMINDER_ACTIONS",
        },
      ],
    });
  } catch {
    // Ignore on non-native web
  }
}

export function showBrowserNotification(title: string, body: string, sound: string = "chime") {
  playNotificationSound(sound);
  if (typeof window !== "undefined" && "Notification" in window && Notification.permission === "granted") {
    try {
      new Notification(title, { body, icon: "/icon.svg" });
    } catch {
      // SW fallback
    }
  }
}

function urlBase64ToUint8Array(base64String: string): Uint8Array<ArrayBuffer> {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const rawData = window.atob(base64);
  const buffer = new ArrayBuffer(rawData.length);
  const outputArray = new Uint8Array(buffer);
  for (let i = 0; i < rawData.length; ++i) {
    outputArray[i] = rawData.charCodeAt(i);
  }
  return outputArray;
}
