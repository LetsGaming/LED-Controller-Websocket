import { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'io.github.letsgaming.ledcontroller',
  appName: 'LED Controller',
  webDir: 'dist',
  server: {
    androidScheme: 'https'
  }
};

export default config;
