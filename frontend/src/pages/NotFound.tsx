import { Link } from 'react-router-dom';
import ProductArt from '../components/ProductArt';

export default function NotFound() {
  return (
    <div className="container empty empty--page">
      <div className="notfound-art">
        <ProductArt art="kulhad" palette={['#c97a55', '#93533a', '#3b2418']} seed="404" />
      </div>
      <h1>This page went back to the kiln</h1>
      <p>We could not find what you were looking for.</p>
      <Link to="/" className="btn btn--primary">Return home</Link>
    </div>
  );
}
