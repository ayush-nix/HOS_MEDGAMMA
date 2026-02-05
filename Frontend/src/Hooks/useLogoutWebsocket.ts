'use client';

// import useLogut from "./iamlogout";

let ws: WebSocket | null = null;
let redirectCallback: ((url: string)=> void)  | null = null;

interface LogoutMessage {
  type: 'logout';
  saml_response?: string;
  saml_request?: string;
  url?: string;
}



export function connectLogoutWebSocket(userId: string, onredirect: (url: string)=> void) {
//  const {handleLogout} = useLogut()

  if (ws && ws.readyState === WebSocket.OPEN) {
    return;
  }
  
  redirectCallback = onredirect
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const wsUrl = `${protocol}//${window.location.host}/api/v1/auth/ws/logout`;

  ws = new WebSocket(wsUrl);

  ws.onopen = () => {
    console.log('WebSocket connected for logout notifications');
    ws?.send(JSON.stringify({ user_id: userId }));
  };

  ws.onmessage = (event) => {
    try {
      const message: LogoutMessage = JSON.parse(event.data);
      
      if (message.type === 'logout') {
        console.log('Received logout notification');
        
        // Clear localStorage
        localStorage.clear();
        
        // Determine the IAM URL
        let iamUrl = '';
        if (message.saml_response) {
          iamUrl = `https://iam2.army.mil/IAM/logout?SAMLResponse=${message.saml_response}`;
          console.log(iamUrl)
        } else if (message.url) {
          iamUrl = message.url;
        }
        // } else if (message.saml_request) {
        //   iamUrl = `https://iam2.army.mil/IAM/singleAppLogout?SAMLRequest=${message.saml_request}`;
        // }
        
        // Redirect to IAM portal
        if (iamUrl && redirectCallback) {
          console.log('-----', iamUrl)
          redirectCallback(iamUrl)
        }
      }
    } catch (error) {
      console.error('Error processing WebSocket message:', error);
    }
  };

  ws.onerror = (error) => {
    console.error('WebSocket error:', error);
  };

  ws.onclose = () => {
    console.log('WebSocket disconnected');
    ws = null;
  };
}

export function disconnectLogoutWebSocket() {
  if (ws) {
    ws.close();
    ws = null;
  }
}


