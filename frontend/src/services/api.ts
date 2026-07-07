const API_BASE = "http://127.0.0.1:8000/api";

const getHeaders = (token?: string) => {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  return headers;
};

export const apiService = {
  // Auth endpoints
  async login(email: string, password: string) {
    const response = await fetch(`${API_BASE}/auth/login`, {
      method: "POST",
      headers: getHeaders(),
      body: JSON.stringify({ email, password }),
    });
    if (!response.ok) {
      const data = await response.json();
      let errMsg = "Login failed";
      if (typeof data.detail === "string") errMsg = data.detail;
      throw new Error(errMsg);
    }
    return response.json();
  },

  async signup(email: string, password: string) {
    const response = await fetch(`${API_BASE}/auth/signup`, {
      method: "POST",
      headers: getHeaders(),
      body: JSON.stringify({ email, password }),
    });
    if (!response.ok) {
      const data = await response.json();
      let errMsg = "Signup failed";
      if (typeof data.detail === "string") errMsg = data.detail;
      throw new Error(errMsg);
    }
    return response.json();
  },

  // Chat thread management
  async getThreads(token: string) {
    const response = await fetch(`${API_BASE}/chats`, {
      headers: getHeaders(token),
    });
    if (!response.ok) throw new Error("Failed to fetch threads");
    return response.json();
  },

  async createThread(title: string, token: string) {
    const response = await fetch(`${API_BASE}/chats`, {
      method: "POST",
      headers: getHeaders(token),
      body: JSON.stringify({ title }),
    });
    if (!response.ok) throw new Error("Failed to create thread");
    return response.json();
  },

  async deleteThread(chatId: number, token: string) {
    const response = await fetch(`${API_BASE}/chats/${chatId}`, {
      method: "DELETE",
      headers: getHeaders(token),
    });
    if (!response.ok) throw new Error("Failed to delete thread");
    return true;
  },

  // Messaging endpoints
  async getMessages(chatId: number, token: string) {
    const response = await fetch(`${API_BASE}/chats/${chatId}/messages`, {
      headers: getHeaders(token),
    });
    if (!response.ok) throw new Error("Failed to fetch messages");
    return response.json();
  },

  async sendQuery(chatId: number, query: string, token: string) {
    const response = await fetch(`${API_BASE}/chats/${chatId}/query`, {
      method: "POST",
      headers: getHeaders(token),
      body: JSON.stringify({ query }),
    });
    if (!response.ok) {
      const data = await response.json();
      let errMsg = "Query execution failed";
      if (typeof data.detail === "string") {
        errMsg = data.detail;
      } else if (Array.isArray(data.detail)) {
        errMsg = data.detail.map((err: any) => {
          const field = err.loc ? err.loc[err.loc.length - 1] : "field";
          return `${field}: ${err.msg}`;
        }).join(', ');
      }
      throw new Error(errMsg);
    }
    return response.json();
  },
};
