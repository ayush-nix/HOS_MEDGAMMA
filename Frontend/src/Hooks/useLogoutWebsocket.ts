'use client';

// import useLogut from "./iamlogout";

let ws: WebSocket | null = null;
let redirectCallback: ((url: string) => void) | null = null;

interface LogoutMessage {
  type: 'logout';
  saml_response?: string;
  saml_request?: string;
  url?: string;
}

let currentUserId: string | null = null;
let reconnectTimeout: NodeJS.Timeout | null = null;

export function connectLogoutWebSocket(userId: string, onredirect: (url: string) => void) {
  // If the userId has changed, close the old connection and start a new one
  if (ws && currentUserId !== userId) {
    // console.log(`Logout WS: User ID changed from ${currentUserId} to ${userId}. Reconnecting...`);
    disconnectLogoutWebSocket();
  }

  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
    return;
  }

  if (reconnectTimeout) {
    clearTimeout(reconnectTimeout);
    reconnectTimeout = null;
  }

  currentUserId = userId;
  redirectCallback = onredirect;
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const wsUrl = `${protocol}//${window.location.host}/api/v1/auth/ws/logout`;

  // console.log(`Connecting to Logout WS: ${wsUrl} for user ${userId}`);
  ws = new WebSocket(wsUrl);

  ws.onopen = () => {
    // console.log('Logout WebSocket connected');
    ws?.send(JSON.stringify({ user_id: userId }));
  };

  ws.onmessage = (event) => {
    try {
      const message: LogoutMessage = JSON.parse(event.data);

      if (message.type === 'logout') {
        // console.log('Logout message received, redirecting...');
        // Clear localStorage
        localStorage.clear();

        // Determine the IAM URL
        let iamUrl = '';
        if (message.saml_response) {
          iamUrl = `https://iam2.army.mil/IAM/logout?SAMLResponse=${message.saml_response}`;
        } else if (message.url) {
          iamUrl = message.url;
        }

        // Redirect to IAM portal
        if (iamUrl && redirectCallback) {
          redirectCallback(iamUrl);
        }
      }
    } catch (err: unknown) {
      console.error('Failed to parse logout WebSocket message', err);
    }
  };

  ws.onerror = (err) => {
    console.error('Logout WebSocket error', err);
  };

  ws.onclose = () => {
    // console.log('Logout WebSocket closed. Retrying in 5s...');
    ws = null;
    // Don't retry if we don't have a userId anymore
    if (currentUserId) {
      reconnectTimeout = setTimeout(() => connectLogoutWebSocket(userId, onredirect), 5000);
    }
  };
}

export function disconnectLogoutWebSocket() {
  currentUserId = null;
  if (reconnectTimeout) {
    clearTimeout(reconnectTimeout);
    reconnectTimeout = null;
  }
  if (ws) {
    ws.close();
    ws = null;
  }
}


