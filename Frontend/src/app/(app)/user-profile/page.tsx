'use client';

import React from 'react';
import Topbar from '@/Components/Layout/Topbar';

const UserProfilePage = () => {
  return (
    <div className="min-h-screen bg-background">
      <Topbar title="User Profile" />
      <div className="container mx-auto px-4 py-8">
        <div className="max-w-4xl mx-auto">
          <div className="bg-card rounded-lg shadow-sm p-6">
            <h1 className="text-2xl font-bold mb-4">User Profile</h1>
            <p className="text-muted-foreground mb-6">
              Manage your account settings and preferences.
            </p>
            <div className="bg-army-olive/5 p-4 rounded-lg border border-army-olive/20">
              <p className="text-army-forest">
                This feature is currently under development. Check back soon!
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default UserProfilePage;
